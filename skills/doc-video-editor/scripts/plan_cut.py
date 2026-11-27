"""Plan thematic rough-cut with J-cuts, pause snapping, alternating audio tracks, and duration cap."""
import argparse
import bisect
import json
import math


def silence_fraction(silences: list, sil_starts: list, t0: float, t1: float) -> float:
    if t1 <= t0:
        return 0.0
    total = 0.0
    idx = max(0, bisect.bisect_left(sil_starts, t0) - 1)
    while idx < len(silences) and silences[idx][0] < t1:
        a, b = max(t0, silences[idx][0]), min(t1, silences[idx][1])
        if b > a:
            total += b - a
        idx += 1
    return total / (t1 - t0)


def snap_start(silences: list, t: float, min_bound: float) -> float:
    best, best_dist = t, 999.0
    for s, e in silences:
        if abs(e - t) <= 0.25 and min_bound <= e <= t + 0.02 and abs(e - t) < best_dist:
            best_dist, best = abs(e - t), e
        if s <= t <= e:
            return max(min_bound, t)
    return max(min_bound, best)


def snap_end(silences: list, t: float, max_bound: float) -> float:
    best, best_dist = t, 999.0
    for s, e in silences:
        if abs(s - t) <= 0.30 and t - 0.02 <= s <= max_bound and abs(s - t) < best_dist:
            best_dist, best = abs(s - t), s
        if s <= t <= e:
            return min(max_bound, t)
    return min(max_bound, best)


def main():
    ap = argparse.ArgumentParser(description="Build Resolve-ready plan.json from keep.json and transcript/silences.")
    ap.add_argument("--keep", required=True)
    ap.add_argument("--transcript", required=True)
    ap.add_argument("--silences", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--sync-offset-frames", type=int, required=True, help="Video offset = audio_frame + sync_offset.")
    ap.add_argument("--fps", type=int, default=25)
    ap.add_argument("--max-pause", type=float, default=2.0)
    ap.add_argument("--pause-keep", type=float, default=0.80)
    ap.add_argument("--jcut-frames", type=int, default=15)
    ap.add_argument("--max-total-sec", type=float, default=780.0)
    args = ap.parse_args()

    with open(args.keep) as f:
        keep = json.load(f)
    with open(args.transcript) as f:
        tr = json.load(f)
    with open(args.silences) as f:
        silences = json.load(f)["silences"]

    words = tr["words"]
    sil_starts = [s[0] for s in silences]
    shots = []

    for seg in keep["segments"]:
        w_from, w_to = seg["from"], seg["to"]
        lead_in, tail = seg.get("lead_in", 0.4), seg.get("tail", 0.7)
        scene_start = seg.get("scene_start", True)
        prev_cut_end = words[w_from - 1]["end"] + 0.02 if w_from > 0 else 0.0
        next_cut_start = words[w_to + 1]["start"] - 0.02 if w_to + 1 < len(words) else tr["duration"]

        sub_ranges = []
        cur = w_from
        for wi in range(w_from, w_to):
            gap = words[wi + 1]["start"] - words[wi]["end"]
            if (
                gap > args.max_pause
                and (wi - cur + 1) >= 8
                and (words[wi]["end"] - words[cur]["start"]) >= 4.0
                and (w_to - wi) >= 8
                and silence_fraction(silences, sil_starts, words[wi]["end"], words[wi + 1]["start"]) >= 0.85
            ):
                sub_ranges.append((cur, wi))
                cur = wi + 1
        sub_ranges.append((cur, w_to))

        for idx_sr, (sf_w, st_w) in enumerate(sub_ranges):
            t0 = max(prev_cut_end, words[sf_w]["start"] - lead_in) if idx_sr == 0 else snap_start(silences, words[sf_w]["start"] - 0.55 * args.pause_keep, words[sf_w - 1]["end"] + 0.05)
            t1 = min(next_cut_start, words[st_w]["end"] + tail) if idx_sr == len(sub_ranges) - 1 else snap_end(silences, words[st_w]["end"] + 0.45 * args.pause_keep, words[st_w + 1]["start"] - 0.05)
            a_sf, a_ef = int(math.floor(t0 * args.fps)), int(math.ceil(t1 * args.fps))
            if a_ef - a_sf >= 25:
                shots.append({"seg_id": seg["id"], "w_from": sf_w, "w_to": st_w, "a_sf": a_sf, "a_ef": a_ef, "scene_start": scene_start and idx_sr == 0})

    v_pieces, a_pieces = [], []
    rec_cursor = 90000
    zoom_toggle = False
    xf_half = 5

    for i, sh in enumerate(shots):
        a_sf, a_ef = sh["a_sf"], sh["a_ef"]
        jcut = args.jcut_frames if (i > 0 and sh["scene_start"] and (a_ef - a_sf) > 45) else 0
        if jcut > 0:
            a_rec_start = rec_cursor - jcut
            a_rec_end = a_rec_start + (a_ef - a_sf)
            v_sf, v_ef = a_sf + args.sync_offset_frames + jcut, a_ef + args.sync_offset_frames
            fade_in, fade_out = 6, 8
        else:
            lead_xf = xf_half if (i > 0 and a_sf >= xf_half) else 0
            a_rec_start = rec_cursor - lead_xf
            a_rec_end = rec_cursor + (a_ef - a_sf)
            v_sf, v_ef = a_sf + args.sync_offset_frames, a_ef + args.sync_offset_frames
            fade_in, fade_out = (6 if i > 0 else 4), 8

        if i > 0 and jcut == 0:
            a_pieces[-1]["a_ef"] += xf_half
            a_pieces[-1]["rec_end"] += xf_half

        v_dur = v_ef - v_sf
        v_rec_start, v_rec_end = rec_cursor, rec_cursor + v_dur
        rec_cursor = v_rec_end

        a_pieces.append({
            "shot_idx": i, "seg_id": sh["seg_id"], "track": 1 if (i % 2 == 0) else 2,
            "a_sf": a_sf - (xf_half if (jcut == 0 and i > 0 and a_sf >= xf_half) else 0),
            "a_ef": a_ef, "rec_start": a_rec_start, "rec_end": a_rec_end,
            "fade_in": fade_in, "fade_out": fade_out, "is_jcut": jcut > 0,
        })
        zoom_toggle = False if sh["scene_start"] else not zoom_toggle
        z = 1.0 if sh["scene_start"] else (1.075 if zoom_toggle else 1.0)
        v_pieces.append({"shot_idx": i, "seg_id": sh["seg_id"], "v_sf": v_sf, "v_ef": v_ef, "rec_start": v_rec_start, "rec_end": v_rec_end, "zoom": z})

    doc_sec = (rec_cursor - 90000) / args.fps
    assert doc_sec <= args.max_total_sec, f"Planned doc {doc_sec:.1f}s exceeds max {args.max_total_sec:.1f}s"

    with open(args.out, "w") as f:
        json.dump({"shots": shots, "v_pieces": v_pieces, "a_pieces": a_pieces}, f, indent=2)
    print(f"Planned {len(shots)} shots ({doc_sec:.1f}s) -> {args.out}")


if __name__ == "__main__":
    main()
