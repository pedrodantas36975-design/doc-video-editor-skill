# Cross-Camera Color Matching (Sony Rec.709 + iPhone Rec.2100 HLG)

## 1. Why iPhone HLG Clips Look Washed-Out and Yellow in `davinciYRGB`
Modern iPhones shoot `10-bit yuv420p10le` with `color_primaries=9` (**BT.2020**) and `color_trc=18` (**ARIB STD-B67 HLG**).
In an unmanaged `davinciYRGB` (`Rec.709`) timeline:
- A 1D/3-channel `SetCDL` **cannot** rotate BT.2020 primaries into Rec.709 primaries (`3x3` color matrix). Leaving BT.2020 uncorrected makes reds/blues look desaturated (*"sem cor"*) while shifting skin and walls muddy yellow, and HLG OETF lifts diffuse whites into chalky clipping.
- Resolve's stock `HLG to Gamma 2.4.cube` expects HDR nit scaling and blows out SDR timelines (`>60%` clipped pixels).

### Solution: Custom `BT.2020 HLG -> Rec.709` 3D LUT + Fine CDL (`scripts/generate_hlg_lut.py`)
Generate a `33x33x33` `.cube` LUT combining:
1. Official **ITU-R BT.2100 inverse HLG OETF** + subtle system OOTF (`Y^0.12`).
2. Calibrated SDR exposure scale (`1.32`) so 75% diffuse white lands safely near `0.68` display (`~173` RGB) with zero highlight blow-out.
3. Official **`3x3` BT.2020 -> Rec.709 linear matrix** restoring true vibrant reds, blues, yellows, and natural skin.
4. Soft Reinhard highlight knee (`L / (1 + 0.45 * L)`) + `1/2.22` display gamma (`peak <= 225` RGB -> `0.0%` clipping).

Apply `item.SetLUT(1, "Custom_Pedro/HLG_BT2020_to_Rec709_Natural.cube")` ONLY to iPhone HLG clips, then apply minor per-clip `SetCDL` tweaks (`Slope ~ 0.80..0.96`, `Power ~ 1.04..1.06`) to match Sony A-roll brightness and white balance.

## 2. Fixing Main Sony Camera Exposure & Auto-WB Drift
Long single-take Sony recordings often drift from icy cyan-blue (`wall=(158, 193, 218)`, paper blue clipped at `254`) to warm AWB jumps (`wall=(177, 198, 199)`).

- Sample 3 unobstructed background wall ROIs per clip and pick the brightest neutral patch (immune to temporary hand/painting occlusions).
- Solve per-clip `Slope = TARGET_WALL / wall_raw` (e.g., `TARGET_WALL = (164, 157, 148)` matched to reference phone photo), scaling all 3 channels down proportionally whenever estimated `p99 * Slope > 232` so desk paper and highlights NEVER clip (`0.0%` >= `240/250`).
- Apply `Offset = -0.015`, `Power = 1.060`, `Saturation = 1.08`.

## 3. Visual Audit Gate
Export stills from Resolve across intro, early/mid/warm/dark Sony cuts, rotated `IMG_2632` Cam-2, B-rolls, and outro. Assert `clip >= 240 == 0.0%` and inspect the stitched contact sheet visually.
