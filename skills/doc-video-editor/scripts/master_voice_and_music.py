"""Speech mastering (EQ, dynamics, -5 dBFS lookahead limiter) + MDX-Net music separation + score bed builder."""
import argparse
import json
import wave
import av
import numpy as np


def peaking_db(f: np.ndarray, f0: float, q: float, gain_db: float) -> np.ndarray:
    oct_dist = np.log2(np.maximum(f, 1.0) / f0)
    bw = 1.0 / max(q, 0.2)
    return gain_db * np.exp(-0.5 * (oct_dist / (0.55 * bw)) ** 2)


def master_dialogue(audio_path: str, silences_path: str, out_wav: str, gain_floor: float = 0.72):
    """Apply broadcast lav-mic EQ, subtle hum cushion, soft 2.1:1 compression, and -5 dBFS lookahead limiting."""
    sr = 48000
    c = av.open(audio_path)
    res = av.AudioResampler(format="fltp", layout="mono", rate=sr)
    x = np.concatenate([rf.to_ndarray()[0] for fr in c.decode(audio=0) for rf in res.resample(fr)]).astype(np.float32)
    c.close()

    with open(silences_path) as f:
        sils = json.load(f)["silences"]

    noise_blocks = []
    for s in sils:
        a0, a1 = (s[0], s[1]) if isinstance(s, (list, tuple)) else (s["start"], s["end"])
        if a1 - a0 >= 1.5 and a0 > 60:
            seg = x[int((a0 + 0.3) * sr): int((a1 - 0.3) * sr)]
            if len(seg) >= 2048 and np.max(np.abs(seg)) < 0.02:
                for p in range(0, len(seg) - 2048, 2048):
                    noise_blocks.append(np.abs(np.fft.rfft(seg[p:p + 2048] * np.hanning(2048))) ** 2)
                    if len(noise_blocks) >= 240:
                        break
        if len(noise_blocks) >= 240:
            break

    n_fft, hop = 2048, 512
    win = np.hanning(n_fft + 1)[:-1].astype(np.float32)
    freqs = np.fft.rfftfreq(n_fft, 1.0 / sr).astype(np.float32)

    hpf = 1.0 / np.sqrt(1.0 + (75.0 / np.maximum(freqs, 1.0)) ** 8)
    lpf = 1.0 / np.sqrt(1.0 + (freqs / 12000.0) ** 4)
    lpf[0] = 0.0
    eq_db = (
        peaking_db(freqs, 215.0, 1.1, -3.0)
        + peaking_db(freqs, 415.0, 1.8, -1.8)
        + peaking_db(freqs, 1200.0, 0.7, +1.0)
        + peaking_db(freqs, 2700.0, 0.8, +1.6)
        + peaking_db(freqs, 5600.0, 1.3, -2.5)
    )
    eq_gain = (hpf * lpf * (10.0 ** (eq_db / 20.0))).astype(np.float32)
    eq_gain[0] = 0.0

    psd_noise_smooth = None
    if noise_blocks:
        psd_eq = np.mean(noise_blocks, axis=0).astype(np.float32) * (eq_gain ** 2)
        k5 = np.ones(5, dtype=np.float32) / 5.0
        psd_noise_smooth = np.convolve(np.pad(psd_eq, 2, mode="edge"), k5, mode="valid")

    pad = n_fft // 2
    xp = np.pad(x, (pad, pad + hop))
    total_frames = 1 + (len(xp) - n_fft) // hop
    y = np.zeros(len(xp), dtype=np.float32)
    wsum = np.zeros(len(xp), dtype=np.float32)
    w2 = win * win
    prev_gain = np.ones(len(freqs), dtype=np.float32)

    for f0 in range(0, total_frames, 4096):
        f1 = min(f0 + 4096, total_frames)
        nf = f1 - f0
        s_start = f0 * hop
        seg = xp[s_start: s_start + (nf - 1) * hop + n_fft]
        frames = np.lib.stride_tricks.as_strided(seg, shape=(nf, n_fft), strides=(seg.strides[0] * hop, seg.strides[0]))
        Z = np.fft.rfft(frames * win[None, :], axis=1) * eq_gain[None, :]
        if psd_noise_smooth is not None:
            P = Z.real ** 2 + Z.imag ** 2
            P_f = 0.25 * np.pad(P[:, :-1], ((0, 0), (1, 0)), mode="edge") + 0.5 * P + 0.25 * np.pad(P[:, 1:], ((0, 0), (0, 1)), mode="edge")
            snr = np.sqrt(np.minimum(psd_noise_smooth[None, :] / (P_f + 1e-12), 1.0))
            G_inst = np.maximum(gain_floor, 1.0 - 0.70 * snr)
            G = np.empty_like(G_inst)
            pg = prev_gain
            for i in range(nf):
                pg = 0.65 * pg + 0.35 * G_inst[i]
                G[i] = pg
            prev_gain = pg
            Z *= G
        rec = np.fft.irfft(Z, n=n_fft, axis=1).astype(np.float32) * win[None, :]
        for i in range(nf):
            idx = s_start + i * hop
            y[idx: idx + n_fft] += rec[i]
            wsum[idx: idx + n_fft] += w2

    m = wsum > 1e-8
    y[m] /= wsum[m]
    y = y[pad: pad + len(x)].copy()

    # Bring median active blocks to -21.0 dBFS
    blk = 480
    n_blk = len(y) // blk
    blk_rms = np.sqrt(np.mean(y[: n_blk * blk].reshape(n_blk, blk) ** 2, axis=1) + 1e-12)
    med_active = float(np.percentile(blk_rms, 70))
    y *= (10.0 ** (-21.0 / 20.0)) / max(med_active, 1e-6)

    blk_rms = np.sqrt(np.mean(y[: n_blk * blk].reshape(n_blk, blk) ** 2, axis=1) + 1e-12)
    env = np.empty_like(blk_rms)
    e = blk_rms[0]
    for i in range(n_blk):
        r = blk_rms[i]
        e = 0.55 * e + 0.45 * r if r > e else 0.945 * e + 0.055 * r
        env[i] = e
    env_db = 20.0 * np.log10(env + 1e-9)
    gr_db = -np.maximum(0.0, env_db - (-23.0)) * (1.0 - 1.0 / 2.1)
    y *= np.interp(np.arange(len(y)), (np.arange(n_blk) + 0.5) * blk, 10.0 ** (gr_db / 20.0)).astype(np.float32)

    ceil = 10.0 ** (-5.0 / 20.0)
    sub = 48
    n_sub = len(y) // sub
    sub_pk = np.max(np.abs(y[: n_sub * sub].reshape(n_sub, sub)), axis=1)
    pad_pk = np.pad(sub_pk, 15, mode="edge")
    dil_pk = np.max(np.lib.stride_tricks.as_strided(pad_pk, shape=(n_sub, 31), strides=(pad_pk.strides[0], pad_pk.strides[0])), axis=1)
    req_g = np.minimum(1.0, ceil / np.maximum(dil_pk, 1e-9))
    lim_g = np.empty_like(req_g)
    lg = 1.0
    for i in range(n_sub):
        rg = req_g[i]
        lg = 0.75 * lg + 0.25 * rg if rg < lg else min(1.0, 0.985 * lg + 0.015 * rg)
        lim_g[i] = lg
    y *= np.interp(np.arange(len(y)), (np.arange(n_sub) + 0.5) * sub, lim_g).astype(np.float32)

    soft_ceil = 10.0 ** (-4.5 / 20.0)
    y = soft_ceil * np.tanh(y / soft_ceil)

    pcm = np.clip(np.round(y * 32767.0), -32768, 32767).astype("<i2")
    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    print(f"Mastered {out_wav} | pk={20*np.log10(np.max(np.abs(y))):.2f} dBFS | rms={20*np.log10(np.sqrt(np.mean(y**2))):.1f} dBFS")


def main():
    ap = argparse.ArgumentParser(description="Master dialogue WAV cleanly for Resolve Voice Isolation.")
    ap.add_argument("--input", required=True, help="Raw dialogue audio path.")
    ap.add_argument("--silences", required=True, help="silences.json path.")
    ap.add_argument("--out", required=True, help="Output mastered 48kHz WAV path.")
    ap.add_argument("--gain-floor", type=float, default=0.72, help="Offline Wiener floor (default: 0.72).")
    args = ap.parse_args()
    master_dialogue(args.input, args.silences, args.out, gain_floor=args.gain_floor)


if __name__ == "__main__":
    main()
