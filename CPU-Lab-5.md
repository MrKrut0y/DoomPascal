# DoomPascal CPU Lab 5 · Windows x64

Experimental build based on 0.5.8 for CPUs with AVX but no AVX2. Lab 5 accelerates VFMADD231PS with XMM registers and keeps the previous calculation for difficult rounding cases. It can group several FMA3 instructions in one Windows exception even when one or two supported register operations separate them.

## Testing

1. Close DOOM and the previous build. Back up your saves and extract the ZIP to a fresh folder outside the game.
2. Run `.\DoomPascal.exe --cpu-test` in PowerShell from that folder. Look for **six PASS lines**. If a check fails, stop and share the output.
3. Launch `DoomPascal.exe`. Use the same menu option, save and settings as Lab 4. For a first test, option **2** skips intros.
4. Compare FPS in the same part of the level. If audio stutters, note roughly how long after launch it happened, whether the picture stopped too and how long it lasted. Keep the console open until file restoration finishes.
5. Copy `%LOCALAPPDATA%\DoomPascalAlpha1\evidence\cpu-lab-5.json` before your next run. Review and share it with your CPU model, the last three PASS lines and your observations. The launcher does not record sound or send reports automatically.

## Report

- `sampled_packed_fma` and `sampled_fma_after_register_gap` count sampled operations using the new arithmetic or grouped across register operations. These counts can overlap.
- `mean_stage_us` shows average microseconds per sampled handler call. Lab 5 removes forced address rechecks that skewed Lab 4 timing. Comparing these averages directly cannot establish an FPS gain.
- `slow_present_windows` lists up to 12 short intervals with the lowest rate of presentation calls. Loading, pausing and switching windows may appear here. Times are seconds from the start of the launcher session. These samples alone cannot explain audio stutters.
- `recent_samples` holds up to 60 snapshots about ten seconds apart. The report may include up to four samples of unrecognized instructions, up to 15 bytes each.

Only selected AVX2, FMA3, BMI1, BMI2 and MOVBE load instructions in the main executable after Vulkan setup are supported. LZCNT can execute as BSR without raising an exception on older CPUs. Crashes, incorrect results and low FPS are possible. The self-test uses exception markers on capable hardware. Test gameplay separately.
