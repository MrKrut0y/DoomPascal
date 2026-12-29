# DoomPascal CPU Lab 3 · Windows x64

Experimental build based on 0.5.8 for processors with AVX but no AVX2. Lab 3 speeds up single-precision FMA arithmetic. On CPUs without FMA3 it can process up to 16 consecutive supported FMA3 instructions per Windows exception. The game executable stays unchanged. Actual results depend on the instructions the game uses.

## Try it

1. Close DOOM and any other instance of DoomPascal. Back up your saves. Extract the ZIP to a new folder outside the game.
2. Open PowerShell there and run `.\DoomPascal.exe --cpu-test`. Look for **four PASS lines**. If any check fails, stop and share the console output.
3. Run `DoomPascal.exe` and select **2** to skip intros. For a comparison with Lab 2, use the same menu option and settings as before. The CPU fallback is automatic.
4. Leave the console open until the original files are restored. Please share the last PASS line, CPU model, last screen reached and `%LOCALAPPDATA%\DoomPascalAlpha1\evidence\cpu-lab-3.json`. The report updates about every 10 seconds during launch and again at exit. Copy it before the next run.

## Reading the results

- `single` and `grouped` measure microseconds per instruction in a synthetic test of single operations and chains of four. On FMA-capable hardware the test uses an exception marker.
- `emulated_fma3` includes all replacements. `avoided_fma_exceptions` counts extra operations handled in the same exception. Isolated instructions cannot be grouped.
- `mean_sampled_handler_us` samples the time inside the handler every 64 exceptions. Windows dispatch and resume time are excluded.
- `recent_samples` shows up to 60 snapshots of cumulative counters and available system RAM. `present_calls` counts presentation calls. It does not establish gameplay FPS.
- `unsupported` and `missing_context_or_operand` flag unhandled operations. `unknown_instruction_windows` can contain up to four samples of up to 15 bytes each from the failing instructions.

Only selected AVX2, FMA3, BMI1, BMI2 and MOVBE load forms in the main executable after Vulkan setup are covered. LZCNT may run as BSR on older CPUs without raising an exception. Crashes, incorrect results and slowdowns are possible. Passing the self-test does not guarantee gameplay.
