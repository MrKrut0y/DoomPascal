# DoomPascal CPU Lab 1 · Windows x64

Experimental build based on 0.5.8 for CPUs with AVX but no AVX2. Gameplay on those CPUs is unverified.

1. Extract to a separate directory outside the game. Close the game and other mod instances.
2. In PowerShell next to DoomPascal.exe run `.\DoomPascal.exe --cpu-test`. This test runs without Steam or the game. Look for two PASS lines. Save any failure text.
3. Back up saves, open DoomPascal.exe and choose standard launch or skip intros. The CPU fallback is independent of RT Off. Wait for file restoration after exit.
4. Check `%LOCALAPPDATA%\DoomPascalAlpha1\evidence\cpu-lab-1.json` after the game exits. Include the CPU model and last visible screen with the report. For Vulkan check failures see `gpu-check-cpu-lab-1.txt` in the same directory.

## Report

- `native_avx2` means the CPU supports AVX2. The fallback stays off in the game. The standalone test uses a test-only exception marker.
- `avx_fallback` means the handler is active. Check `emulated_vpcmpeqd` for the number of replacements.
- `not_attached` means the session ended before the proxy attached or the game did not load it.
- `avx_unavailable` or `handler_unavailable` means the fallback cannot run.
- `unsupported` counts unhandled illegal instructions in the main game module. `missing_context` counts cases where the required register state was unavailable.

The handler starts during Vulkan initialization. Only VEX-encoded 256-bit VPCMPEQD with register operands in the main executable is supported. The game EXE stays unchanged. Crashes before initialization and other instructions are outside the scope of this build. Frequent replacements can significantly reduce FPS.
