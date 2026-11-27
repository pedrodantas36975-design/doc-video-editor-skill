# DaVinci Resolve Studio 21 Scripting Pitfalls

Real-world API traps discovered and verified during documentary editing:

## 1. Track & Timeline Indexing
- **`endFrame` is EXCLUSIVE** in `AppendToTimeline`: `"startFrame": 100, "endFrame": 200` places `100` frames (`100..199`).
- **`AppendToTimeline` on same track overlaps/pushes**: never pass overlapping `recordFrame` ranges on the same track; Resolve silently shifts the second clip rightward!
- **Multichannel iPhone spatial audio spill**: appending an iPhone `.MOV` audio clip (`mediaType: 2`) to `A3` can automatically spawn/spill channels onto `A4`, `A5`, `A6`, `A7` at `0.0 dB`! Always clean up tracks `>= 4` immediately after appending iPhone `.MOV` audio, OR pre-render clean 2ch WAV (`IMG_intro_clean.wav`) and import that instead.
- **Avoid tiny `< 20f` shards in `AppendToTimeline`**: very short pieces after pause splits can be skipped or truncated when appending batches. Enforce minimum chunk duration (`>= 25f` / `>= 4.0s`) during planning, and assert `len(v1) == expected` + `v1[-1].GetEnd() == tl.GetEndFrame()` after building.

## 2. Transforms, Rotation & Scaling
- **90-degree vertical smartphone rotation**: in Resolve, `RotationAngle = 90.0` (positive, NOT `-90.0`) rotates portrait-in-landscape phone footage upright. Always combine with `Scaling = resolve.SCALE_FIT` and `ZoomX = ZoomY = 1.778..1.90` for 16:9 fill. Verify visually via exported still.

## 3. Audio Loudness & Voice Isolation
- **`NormalizeAudioLevel` ignores very low `targetLoudness` (like `-33.0`)**: leaving `AudioVolume` at `0.0`. For background music beds under `-25 LUFS`, set `SetProperty("AudioVolume", ...)` directly.
- **Peak-vs-LUFS Trap**: if you offline-limit dialogue to `-2.0 dBFS` and then run `NormalizeAudioLevel(..., targetLoudness=-17.0, targetLevel=-1.5)`, Resolve pushes hot clips right to `-1.5 dBFS` (causing master bus clipping when summed with music!). Leave **`targetLevel = -4.5`** and **`targetLoudness = -19.0`**, with offline WAV peak ceiling at **`-5.0 dBFS`**.
- **AI Voice Isolation (`SetVoiceIsolationState`)**: `tl.SetVoiceIsolationState(track_idx, {"isEnabled": True, "amount": 52})` works directly via API in Resolve Studio! Keep `amount` around `45–55` to kill impulsive noises (birds/chickens) without vocal crunch, and disable it (`isEnabled: False`) on music/ambience tracks (`A3..A5`).

## 4. LUTs, CDLs, Still Export & Reloading Media
- **`ReplaceClip` for regenerated WAVs**: calling `mp.ImportMedia` on a WAV filename already in Media Pool returns the cached clip. Use `media_pool_item.ReplaceClip(new_path)` to force reload after re-rendering audio.
- **`SetLUT` path**: custom `.cube` LUTs placed under `/Library/Application Support/Blackmagic Design/DaVinci Resolve/LUT/<Subfolder>/<Name>.cube` require calling `proj.RefreshLUTList()` before `item.SetLUT(1, "<Subfolder>/<Name>.cube")`.
- **Do NOT call `item.GetLUT(1)` or `item.GetCDL()`**: `GetCDL()` does not exist on `TimelineItem`, and `GetLUT()` can hang IPC in Resolve 21.
- **`GrabStill` accuracy**: switch to `OpenPage("edit")`, call `tl.SetCurrentTimecode(tc)`, then switch to `OpenPage("color")` before calling `tl.GrabStill()` so the viewer refreshes to the exact frame (especially on consecutive cuts from the same source file). Always return to `OpenPage("edit")` + `"01:00:00:00"` before saving.
