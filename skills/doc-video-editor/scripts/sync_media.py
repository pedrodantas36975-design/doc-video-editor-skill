"""Inspect media metadata and compute cross-correlation audio sync offsets."""
import argparse
import json
import av
import numpy as np


def probe_media(path: str) -> dict:
    """Return video color space and audio stream metadata using PyAV."""
    c = av.open(path)
    info = {"path": path, "video": None, "audio": None}
    if c.streams.video:
        vs = c.streams.video[0]
        cc = vs.codec_context
        info["video"] = {
            "width": vs.width,
            "height": vs.height,
            "fps": float(vs.average_rate) if vs.average_rate else None,
            "pix_fmt": cc.pix_fmt,
            "color_primaries": cc.color_primaries,
            "color_trc": cc.color_trc,
            "colorspace": cc.colorspace,
            "is_hlg": cc.color_trc == 18,
        }
    if c.streams.audio:
        aus = c.streams.audio[0]
        info["audio"] = {
            "codec": aus.codec_context.name,
            "rate": aus.rate,
            "channels": aus.channels,
        }
    c.close()
    return info


def load_envelope(path: str, sr: int = 16000, bin_ms: int = 10) -> tuple[np.ndarray, float]:
    """Decode mono audio and compute normalized log-RMS envelope."""
    c = av.open(path)
    res = av.AudioResampler(format="fltp", layout="mono", rate=sr)
    chunks = [rf.to_ndarray()[0] for fr in c.decode(audio=0) for rf in res.resample(fr)]
    c.close()
    x = np.concatenate(chunks).astype(np.float32)
    hop = int(sr * bin_ms / 1000)
    n_bins = len(x) // hop
    rms = np.sqrt(np.mean(x[: n_bins * hop].reshape(n_bins, hop) ** 2, axis=1) + 1e-12)
    env = np.log1p(rms * 50.0)
    return (env - env.mean()) / (env.std() + 1e-6), bin_ms / 1000.0


def xcorr_offset(ref_env: np.ndarray, qry_env: np.ndarray, dt: float) -> tuple[float, float]:
    """Find lag (in seconds) maximizing normalized correlation of qry inside ref."""
    n = 1 << int(np.ceil(np.log2(len(ref_env) + len(qry_env))))
    corr = np.fft.irfft(np.fft.rfft(ref_env, n) * np.conj(np.fft.rfft(qry_env, n)), n)
    valid = corr[: max(1, len(ref_env) - len(qry_env) + 1)]
    best = int(np.argmax(valid))
    r = float(valid[best] / len(qry_env))
    return best * dt, r


def main():
    ap = argparse.ArgumentParser(description="Probe media and compute audio sync offset.")
    ap.add_argument("--ref", required=True, help="Reference audio/video file (e.g., master recorder).")
    ap.add_argument("--query", help="Secondary clip or music track to locate inside --ref.")
    ap.add_argument("--bin-ms", type=int, default=10, help="Envelope bin width in ms (default: 10).")
    args = ap.parse_args()

    print("REF INFO:", json.dumps(probe_media(args.ref), indent=2))
    if args.query:
        print("QUERY INFO:", json.dumps(probe_media(args.query), indent=2))
        e_ref, dt = load_envelope(args.ref, bin_ms=args.bin_ms)
        e_qry, _ = load_envelope(args.query, bin_ms=args.bin_ms)
        win = min(len(e_qry), int(45.0 / dt))
        head_t, head_r = xcorr_offset(e_ref, e_qry[:win], dt)
        print(f"HEAD SYNC: ref_t={head_t:.3f}s (r={head_r:.4f})")
        if len(e_qry) > int(90.0 / dt):
            tail_off = len(e_qry) - win
            tail_t, tail_r = xcorr_offset(e_ref, e_qry[tail_off:], dt)
            expected = head_t + tail_off * dt
            print(f"TAIL SYNC: ref_t={tail_t:.3f}s (r={tail_r:.4f}, drift={tail_t - expected:+.3f}s)")


if __name__ == "__main__":
    main()
