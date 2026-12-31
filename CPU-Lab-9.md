# DoomPascal CPU Lab 9 · Windows x64

Experimental build based on DoomPascal 0.5.8 for CPUs with AVX but no AVX2. The handler reuses decoded FMA3 chains and processes several SSE operations four lanes at a time. It reads fresh data on every execution.

## Test

1. Close the game and earlier builds. Back up your saves. Extract the archive to a separate folder outside the game.
2. Run `.\DoomPascal.exe --cpu-test` in PowerShell from that folder. Expect **10 PASS lines**. If the test fails, stop and share the output.
3. Start `DoomPascal.exe`. Use the same mode, save and settings as Lab 8, including FSR. Keep the console open until file restoration finishes.
4. Stand still for 15 seconds, then repeat a familiar section for about a minute. Check movement speed, sound and stutter. Exit through the menu soon after a slowdown.
5. Save `%LOCALAPPDATA%\DoomPascalAlpha1\evidence\cpu-lab-9.json` before the next run. Review the file and attach it to the issue. Describe when the slowdown occurred and what was happening.

## Optional speed measurement

If you can see a timer that tracks simulated time, run `.\DoomPascal.exe --time-reference 10`. Wait a few seconds after the level loads. Press **Ctrl+F10** once to start and again when 10 seconds have passed on that timer. Avoid pausing or switching windows. You can repeat this measurement.

You can also use a repeatable event if you know its duration at normal speed. Replace 10 with that duration in seconds. Accuracy depends on your timing and choice of reference. A real-time clock is unsuitable. If you have no reference, use the normal launch.

The last 12 measurements appear in `game_time.intervals`. If 10 seconds took 12.5 real seconds, `relative_speed` is 0.8. The launcher cannot read the engine clock. Without a reference, simulation speed remains unknown. A status of `hotkey_unavailable` means Windows could not register the shortcut.

## Report

- `recent_windows` keeps up to 120 roughly one-second windows of handler activity, estimated handler cost in logical cores, game CPU usage, available memory and presentation rate.
- `present_gaps_ms` counts intervals of at least 50, 100, 250, 500 and 1000 ms. Thresholds overlap. Loading, menus and background time also affect these counters.
- `pacing` highlights long intervals in the foreground and time with ongoing emulation but no new presents. Sampled estimates include scheduling delays and exclude some Windows exception overhead.
- `sampled_chain_replays` counts sampled uses of predecoded chains. Operand read timing now includes intermediate SSE loads.

Only selected instructions after Vulkan initialization are supported. Crashes, incorrect results and low FPS are possible. The self-test simulates exceptions on capable CPUs. The report may include up to four unrecognized instruction samples of up to 15 bytes each. Audio is never recorded. Reports are local and must be shared manually.
