# DoomPascal CPU Lab 2 · Windows x64

Standalone experimental build based on 0.5.8 for CPUs with AVX but no AVX2, including the Core i5-3470. Gameplay on the i5-3470 is unverified.

## Testing

1. Close DOOM and any other mod instance. Extract into a new folder outside the game. Back up your saves.
2. In that folder, run `.\DoomPascal.exe --cpu-test` in PowerShell without starting the game. Look for three PASS lines. If it fails, share the console output.
3. Start DoomPascal.exe from the same folder. Choose 1 or 2. CPUs with AVX but no AVX2 get the fallback automatically, independent of the graphics profile.
4. Keep the console open until the original files are restored. Loading can take a long time. The counters refresh about every 10 seconds. If DOOM crashes or stalls, include the CPU model, last screen and `%LOCALAPPDATA%\DoomPascalAlpha1\evidence\cpu-lab-2.json`. For Vulkan check failures see `gpu-check-cpu-lab-2.txt` in the same folder.

## Report

- `phase` distinguishes in-progress and final reports. `present_calls` counts presentation calls.
- `avx_fallback` means active emulation. `native_avx2` means hardware support. `not_attached` means the proxy has not attached yet.
- `emulated_*` counts replacements by family. `unsupported` counts unhandled illegal instructions. `unknown_instruction_windows` stores up to four samples of up to 15 bytes each starting at the failed instruction. `missing_context_or_operand` counts cases where the handler could not safely continue.

## Limits

Only selected AVX2, FMA3, BMI1, BMI2 and MOVBE load forms in the main EXE after Vulkan initialization are handled, including VFMADD213PS memory operands. Memory stores, some encodings and other modules are outside this test. LZCNT can execute as BSR on older CPUs without raising an exception. Crashes, incorrect results and severe slowdowns are possible. A passing self-test cannot guarantee gameplay. The test uses an exception marker on CPUs with hardware support. Intel SDE is not required.
