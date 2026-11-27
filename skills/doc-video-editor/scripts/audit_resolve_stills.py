"""Export Resolve stills across timeline tracks and check for highlight clipping and color drift."""
import argparse
import glob
import os
import sys
import av
import numpy as np

sys.path.insert(0, "/Library/Application Support/Blackmagic Design/DaVinci Resolve/Developer/Scripting/Modules")
import DaVinciResolveScript as dvr


def frame_to_tc(frame: int, fps: int = 25) -> str:
    s, ff = frame // fps, frame % fps
    return f"{s // 3600:02d}:{(s % 3600) // 60:02d}:{s % 60:02d}:{ff:02d}"


def main():
    ap = argparse.ArgumentParser(description="Audit Resolve timeline stills and highlight clipping.")
    ap.add_argument("--out-dir", required=True, help="Directory to export stills and contact sheet.")
    ap.add_argument("--fps", type=int, default=25, help="Timeline FPS (default: 25).")
    ap.add_argument("--max-stills", type=int, default=12, help="Max sample stills across V1+V2.")
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    for f in os.listdir(args.out_dir):
        if f.endswith((".jpg", ".drx")):
            os.remove(os.path.join(args.out_dir, f))

    resolve = dvr.scriptapp("Resolve")
    proj = resolve.GetProjectManager().GetCurrentProject()
    tl = proj.GetCurrentTimeline()
    v1 = tl.GetItemListInTrack("video", 1)
    v2 = tl.GetItemListInTrack("video", 2)

    picks = []
    if v1:
        step = max(1, len(v1) // max(1, args.max_stills - min(4, len(v2))))
        picks.extend(v1[::step])
    picks.extend(v2[:4])
    picks = picks[: args.max_stills]

    album = proj.GetGallery().GetCurrentStillAlbum()
    for idx, it in enumerate(picks):
        mid = (it.GetStart() + it.GetEnd()) // 2
        tc = frame_to_tc(mid, args.fps)
        resolve.OpenPage("edit")
        tl.SetCurrentTimecode(tc)
        resolve.OpenPage("color")
        st = tl.GrabStill()
        if st:
            album.ExportStills([st], args.out_dir, f"audit_{idx:02d}", "jpg")

    resolve.OpenPage("edit")
    tl.SetCurrentTimecode("01:00:00:00")

    jpgs = sorted(glob.glob(f"{args.out_dir}/*.jpg"))
    tiles = []
    for p in jpgs:
        c = av.open(p)
        arr = next(c.decode(video=0)).to_ndarray(format="rgb24")
        c.close()
        tiles.append(arr[::4, ::4, :])
        r, g, b = arr[:, :, 0].astype(float), arr[:, :, 1].astype(float), arr[:, :, 2].astype(float)
        c240 = np.mean((r >= 240) | (g >= 240) | (b >= 240)) * 100
        print(f"{os.path.basename(p):22s} mean=({r.mean():5.1f},{g.mean():5.1f},{b.mean():5.1f}) R/B={r.mean()/max(b.mean(),1):.2f} clip>=240:{c240:4.1f}%")

    if tiles:
        h, w, _ = tiles[0].shape
        rows = []
        for i in range(0, len(tiles), 4):
            chunk = tiles[i: i + 4]
            while len(chunk) < 4:
                chunk.append(np.zeros((h, w, 3), dtype=np.uint8))
            rows.append(np.hstack(chunk))
        sheet = np.vstack(rows)
        out_sheet = os.path.join(args.out_dir, "audit_sheet.jpg")
        out = av.open(out_sheet, "w")
        st = out.add_stream("mjpeg", rate=1)
        st.width, st.height, st.pix_fmt = sheet.shape[1], sheet.shape[0], "yuvj420p"
        fr = av.VideoFrame.from_ndarray(sheet, format="rgb24")
        for pkt in st.encode(fr):
            out.mux(pkt)
        for pkt in st.encode():
            out.mux(pkt)
        out.close()
        print("Saved contact sheet ->", out_sheet)


if __name__ == "__main__":
    main()
