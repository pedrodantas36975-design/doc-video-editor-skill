"""Generate a non-clipping BT.2020 HLG -> Rec.709 3D .cube LUT and optional Sony wall-matched CDLs."""
import argparse
import json
import os
import av
import numpy as np


M_2020_TO_709 = np.array([
    [ 1.6604910, -0.5876411, -0.0728499],
    [-0.1245505,  1.1328999, -0.0083494],
    [-0.0181508, -0.1005789,  1.1187297],
])


def build_hlg_to_rec709_cube(out_path: str, size: int = 33, exposure_gain: float = 1.32, knee: float = 0.45):
    """Create a 33x33x33 .cube LUT converting ITU-R BT.2100 HLG to Rec.709 with soft highlight roll-off."""
    grid = np.linspace(0.0, 1.0, size)
    B, G, R = np.meshgrid(grid, grid, grid, indexing="ij")
    rgb = np.stack([R, G, B], axis=-1)

    a = 0.17883277
    b_c = 1.0 - 4.0 * a
    c = 0.5 - a * np.log(4.0 * a)
    E = np.where(rgb <= 0.5, (rgb ** 2) / 3.0, (np.exp((rgb - c) / a) + b_c) / 12.0)

    Y = 0.2627 * E[..., 0] + 0.6780 * E[..., 1] + 0.0593 * E[..., 2]
    L_2020 = E * (np.maximum(Y, 1e-6) ** 0.12)[..., None] * exposure_gain
    L_709 = np.maximum(np.einsum("ij,...j->...i", M_2020_TO_709, L_2020), 0.0)
    L_tm = L_709 / (1.0 + knee * L_709)
    out = (np.clip(L_tm, 0.0, 1.0) ** (1.0 / 2.22)).reshape(-1, 3)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        f.write('TITLE "HLG_BT2020_to_Rec709_Natural"\n')
        f.write(f"LUT_3D_SIZE {size}\n")
        for row in out:
            f.write(f"{row[0]:.6f} {row[1]:.6f} {row[2]:.6f}\n")
    print(f"Wrote 3D LUT -> {out_path}")


def compute_wall_cdls(video_path: str, plan_path: str, out_json: str, fps: float = 25.0, target_rgb=(164.0, 157.0, 148.0)):
    """Sample neutral background wall ROIs across each cut to balance AWB jumps without highlight clipping."""
    with open(plan_path) as f:
        v_pieces = json.load(f)["v_pieces"]
    target = np.array(target_rgb, dtype=float)

    c = av.open(video_path)
    cdls = []
    for idx, p in enumerate(v_pieces):
        t_mid = ((p["v_sf"] + p["v_ef"]) / 2.0) / fps
        c.seek(int(t_mid * 1e6), any_frame=False, backward=True)
        arr = next(c.decode(video=0)).to_ndarray(format="rgb24").astype(float)
        h, w, _ = arr.shape
        # Sample left-side wall bands at 25%, 50%, 65% height (override if framing differs)
        patches = [
            arr[int(0.25*h):int(0.35*h), int(0.02*w):int(0.06*w)],
            arr[int(0.48*h):int(0.58*h), int(0.02*w):int(0.06*w)],
            arr[int(0.62*h):int(0.72*h), int(0.02*w):int(0.06*w)],
        ]
        cand = [pt.mean(axis=(0, 1)) for pt in patches if pt.mean() > 130.0] or [pt.mean(axis=(0, 1)) for pt in patches]
        wall = max(cand, key=lambda x: x.mean())
        slope = target / np.maximum(wall, 1.0)
        p99 = np.percentile(arr, 99, axis=(0, 1))
        mx = float(np.max(p99 * slope))
        if mx > 232.0:
            slope *= 232.0 / mx
        cdls.append({
            "idx": idx,
            "t": round(t_mid, 1),
            "Slope": f"{slope[0]:.3f} {slope[1]:.3f} {slope[2]:.3f}",
            "Offset": "-0.015 -0.015 -0.015",
            "Power": "1.060 1.060 1.060",
            "Saturation": "1.08",
        })
    c.close()

    with open(out_json, "w") as f:
        json.dump(cdls, f, indent=2)
    print(f"Saved {len(cdls)} non-clipping CDLs -> {out_json}")


def main():
    ap = argparse.ArgumentParser(description="Generate BT2020-HLG LUT and optional wall-matched CDLs.")
    ap.add_argument("--lut-out", default="/Library/Application Support/Blackmagic Design/DaVinci Resolve/LUT/Custom_Pedro/HLG_BT2020_to_Rec709_Natural.cube")
    ap.add_argument("--video", help="Main Rec.709 video for CDL calculation.")
    ap.add_argument("--plan", help="plan.json containing v_pieces.")
    ap.add_argument("--cdl-out", help="Output JSON path for computed CDLs.")
    args = ap.parse_args()

    build_hlg_to_rec709_cube(args.lut_out)
    if args.video and args.plan and args.cdl_out:
        compute_wall_cdls(args.video, args.plan, args.cdl_out)


if __name__ == "__main__":
    main()
