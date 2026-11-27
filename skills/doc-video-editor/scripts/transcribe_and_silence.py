"""Local word-level transcription (faster-whisper) and 10ms RMS silence detection."""
import argparse
import json
import av
import numpy as np
from faster_whisper import WhisperModel


def compute_silences(audio_path: str, threshold_db: float = -43.0, min_dur_sec: float = 0.25) -> dict:
    """Detect silence regions at 10ms resolution."""
    c = av.open(audio_path)
    res = av.AudioResampler(format="fltp", layout="mono", rate=16000)
    x = np.concatenate([rf.to_ndarray()[0] for fr in c.decode(audio=0) for rf in res.resample(fr)]).astype(np.float32)
    c.close()

    hop = 160  # 10ms @ 16kHz
    n = len(x) // hop
    rms = np.sqrt(np.mean(x[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    rms_db = (20.0 * np.log10(rms)).tolist()
    is_sil = [db < threshold_db for db in rms_db]

    silences = []
    start = None
    for i, s in enumerate(is_sil):
        if s and start is None:
            start = i
        elif not s and start is not None:
            dur = (i - start) * 0.01
            if dur >= min_dur_sec:
                silences.append([round(start * 0.01, 2), round(i * 0.01, 2)])
            start = None
    if start is not None and (len(is_sil) - start) * 0.01 >= min_dur_sec:
        silences.append([round(start * 0.01, 2), round(len(is_sil) * 0.01, 2)])

    return {
        "threshold_db": threshold_db,
        "bin_sec": 0.01,
        "min_dur_sec": min_dur_sec,
        "silences": silences,
        "rms_db": [round(v, 2) for v in rms_db],
    }


def main():
    ap = argparse.ArgumentParser(description="Transcribe audio with word timestamps and detect silences.")
    ap.add_argument("--input", required=True, help="Input audio/video file.")
    ap.add_argument("--out-dir", required=True, help="Directory for transcript_words.json, readable_transcript.txt, silences.json.")
    ap.add_argument("--language", default="pt", help="Whisper language code (default: pt).")
    ap.add_argument("--model", default="small", help="faster-whisper model size (default: small).")
    ap.add_argument("--threshold-db", type=float, default=-43.0, help="Silence threshold in dBFS.")
    args = ap.parse_args()

    model = WhisperModel(args.model, device="cpu", compute_type="int8")
    segs, info = model.transcribe(args.input, language=args.language, word_timestamps=True)

    words = []
    lines = []
    w_idx = 0
    prev_end = 0.0
    for s_idx, seg in enumerate(segs):
        seg_w_start = w_idx
        for w in seg.words or []:
            words.append({"i": w_idx, "word": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3)})
            w_idx += 1
        seg_w_end = max(seg_w_start, w_idx - 1)
        gap = max(0.0, seg.start - prev_end)
        mm, ss = int(seg.start // 60), seg.start % 60
        lines.append(f"[{s_idx:03d} | w{seg_w_start}..w{seg_w_end} | {mm:02d}:{ss:05.2f} | gap={gap:.2f}s] {seg.text.strip()}")
        prev_end = seg.end

    with open(f"{args.out_dir}/transcript_words.json", "w") as f:
        json.dump({"duration": round(info.duration, 3), "words": words}, f, indent=2, ensure_ascii=False)
    with open(f"{args.out_dir}/readable_transcript.txt", "w") as f:
        f.write("\n".join(lines) + "\n")

    sil_data = compute_silences(args.input, threshold_db=args.threshold_db)
    with open(f"{args.out_dir}/silences.json", "w") as f:
        json.dump(sil_data, f)

    print(f"Done: {len(words)} words, {len(lines)} segments, {len(sil_data['silences'])} silences -> {args.out_dir}")


if __name__ == "__main__":
    main()
