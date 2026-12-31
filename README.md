[English](README.md) · [Русский](README.ru.md)

# DoomPascal · CPU Lab 10 · Windows x64

For processors with AVX but no AVX2. This build groups more instructions per handler call and helps check whether frame stalls coincide with low available memory.

Experimental build. Download this Lab separately and extract it to a new folder outside the game. It runs without the main DoomPascal package. Back up your saves, close other builds and sign in to your game client if required.

## Launch

Open **DoomPascal.exe**. Click **Run CPU test** and check for **10/10 PASS**. If it fails, stop and save the report. Check the game path and use Browse if needed. Select a mode and click Play. Wait for file restoration before closing the launcher.

- **1**  Standard launch
- **2**  Skip intros
- **3**  RT Off without intros

Compare with Lab 9 using the same save and settings. For an optional measurement of a known 10-second event run `.\DoomPascal.exe --time-reference 10` in PowerShell and press Ctrl+F10 at the beginning and end. Without a reference the simulation speed is unknown.

CPU Lab 10 groups up to 32 FMA instructions in one handler call. To check memory pressure, play the same section for two minutes, exit the game and save a report. Close unneeded apps and repeat the same section with unchanged settings. Save the second report separately. Leave the page file as configured.

Compare foreground intervals at similar handler rates. The memory_by_foreground_load section groups intervals by available memory and handler load. pages_in_s is system-wide. game_faults_s includes faults serviced without a disk read.

## Reports and updates

Choose **Report a problem → Save report**. Explorer selects the ZIP. Review it and attach it to your issue on GitHub. For a new issue, the second button prepares the ZIP and opens the issue form. No automatic uploads.

The ZIP contains system details, GPU checks and launch diagnostics. It includes a separate Lab file once the test has produced one. Save a separate report for each mode.

**Versions & updates** follows this series by default. Download other builds separately through your browser. Updates are never installed automatically.

For recovery after an interrupted run, close the game and run `.\DoomPascal.exe --restore` in PowerShell from this folder. Use `.\DoomPascal.exe --console` for the console menu.
