# Audio Mastering & Continuous Soundtrack Design

## 1. Lav-Mic Speech Mastering (`master_voice_and_music.py`)
Wireless shirt-clipped lav mics typically exhibit heavy sternum proximity boom (`150–450 Hz` ~`+17 dB` above `1.5–3.5 kHz`), room hum peaks (`~210 Hz`, `~415 Hz`), and high crest-factor (`20–22 dB`) plosives/laughter spikes.

### Proven DSP Chain (48 kHz Mono WAV)
1. **Zero-Phase EQ:**
   - `75 Hz` 4th-order Butterworth HPF (removes AC rumble, table thuds, sub-bass plosives).
   - `-3.0 dB` bell @ `215 Hz` (`Q=1.1`) + `-1.8 dB` @ `415 Hz` (`Q=1.8`) to clean boxiness & hum.
   - Gentle presence: `+1.0 dB` @ `1200 Hz` (`Q=0.7`) + `+1.6 dB` @ `2700 Hz` (`Q=0.8`). Avoid aggressive `+3..+4 dB @ 3.2 kHz` boosts, which sound brittle once AI Voice Isolation is enabled.
   - Smooth de-harsh `-2.5 dB` @ `5600 Hz` (`Q=1.3`) + `12 kHz` LPF roll-off.
2. **Ultra-Gentle Offline Hum Polish:**
   - Measure 240 silence blocks from `silences.json`. Apply soft Wiener attenuation with `GAIN_FLOOR = 0.72` (`~ -2.8 dB` max), letting Resolve Studio AI **Voice Isolation (`amount = 52`)** handle non-stationary noises (chickens, dogs, street clatter) cleanly.
3. **Headroom-Safe Dynamics:**
   - Normalize active speech median RMS to `-21.0 dBFS`.
   - Soft `2.1:1` RMS compressor (`threshold = -23 dBFS`, `attack = 22 ms`, `release = 180 ms`) + slow phrase leveler (`+/- 2.5 dB` weighted by speech activity).
   - `30 ms` lookahead gain-only limiter at `-5.0 dBFS` + `tanh` soft knee at `-4.5 dBFS` (NEVER hard-clip with `np.clip` at `-1..-2 dBFS`).
   - Normalize `A1/A2` in Resolve to `-19.0 LUFS` / `-4.5 dBFS` true-peak limit.

## 2. Intro Vocal-to-Instrumental Transition & Full-Video Score
Never splice mid-lyric or loop bars without verifying exact beat period via FFT autocorrelation + Whisper `word_timestamps=True`.

1. **Stem Separation:** Run `UVR-MDX-NET-Inst_HQ_3.onnx` via `onnxruntime` + NumPy STFT (`n_fft=6144, hop=1024, dim_f=3072, dim_t=256`). Fit least-squares scalar `alpha` between original and normalized instrumental on an instrumental-heavy section so `vocals = orig - alpha * inst` cancels cleanly.
2. **Uncut Intro Transition:**
   - Keep `vocals_intro.wav` (`A4`) and `inst_intro.wav` (`A5`) sample-locked at the exact intro beat-drop frame (`-8.0 dB` in Resolve -> `-17.9 dBFS` RMS solo intro).
   - Pick Pedro's speech entry near the final line of a chorus (`word_timestamps`), then fade `vocals_intro.wav` over **`4.5s`** to finish the last word naturally without cutting any syllable.
   - Over **`5.5s`**, smoothly duck `inst_intro.wav` by `-18 dB` down to `-38..-41 dBFS` under speech, preserving original song tempo without edits.
3. **Full-Video Documentary Bed (`Sain_full_doc_bed.wav`):**
   - Extract calm/drumless pad sections (`lp=1800 Hz`) and rhythmic instrumental blocks (`lp=3200 Hz`), carving a `-5 dB` vocal pocket at `1.8 kHz`.
   - **Compress drum transients** (`3.0x` average ceiling) so kicks/snares never spike above `-24 dBFS`.
   - Crossfade (`2.5s` raised-cosine) alternating mood blocks across the entire film duration, tucked cleanly at **`-41 dBFS` RMS** (`~19–20 dB` below speech), handing off to full vocals for the closing studio montage (`-9.5 dB`).
