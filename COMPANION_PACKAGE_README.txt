Spotify Controller Companion - One-file Windows package
========================================================

For the recipient
-----------------
1. Copy SpotifyControllerCompanion.exe anywhere on a Windows computer.
2. Double-click it. No Python installation is required.
3. The green controller icon appears in the Windows notification area
   (system tray), not as a terminal on the taskbar.
4. Right-click the tray icon to open logs or exit the companion.

The controller firmware must already be installed on the display. Individual
Chrome-tab control additionally needs the included Chrome extension installed
through chrome://extensions. Chrome does not permit local applications to
silently install an unpacked extension.

Application data
----------------
Logs, settings, and caches are stored in:

  %LOCALAPPDATA%\Universal Media Controller

To adjust lyric timing before launching the EXE, set the environment variable:

  setx LYRICS_MANUAL_OFFSET_MS 250

Positive values show lyrics earlier; negative values show them later.

For the developer
-----------------
Run this PowerShell command from the project folder:

  .\build_companion.ps1

The resulting distributable is:

  release\companion\SpotifyControllerCompanion.exe
