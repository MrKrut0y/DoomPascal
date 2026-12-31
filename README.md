[English](README.md) · [Русский](README.ru.md)

# DoomPascal · Freeze Lab 3 · Windows x64

Helps diagnose freezes during gameplay and chapter transitions. This build collects data only.

Experimental build. Download this Lab separately and extract it to a new folder outside the game. It runs without the main DoomPascal package. Back up your saves, close other builds and sign in to your game client if required.

## Launch

Open **DoomPascal-Freeze.exe**. Check the game path and use Browse if needed. Select a mode and click Play. Wait for file restoration before closing the launcher.

- **1**  RT Off
- **2**  Standard launch (automatic profile)

Try a chapter transition. If the game hangs, keep it in focus for 30 seconds. If it stays unresponsive, end only the game process and wait for file restoration.

## Reports and updates

Choose **Report a problem → Save report**. Explorer selects the ZIP. Review it and attach it to your issue on GitHub. For a new issue, the second button prepares the ZIP and opens the issue form. No automatic uploads.

The ZIP contains system details, GPU checks and launch diagnostics. It includes a separate Lab file once the test has produced one. Save a separate report for each mode.

**Versions & updates** follows this series by default. Download other builds separately through your browser. Updates are never installed automatically.

For recovery after an interrupted run, close the game and run `.\DoomPascal-Freeze.exe --restore` in PowerShell from this folder. Use `.\DoomPascal-Freeze.exe --console` for the console menu.
