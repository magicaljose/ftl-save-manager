# FTL Save Manager

A Python/Tkinter desktop app for archiving and restoring runs from *FTL: Faster Than Light*. It can take manual snapshots, autosave when FTL writes new progress to `continue.sav`, and show the ship, crew, and sector for archived runs.

**Game compatibility:** Tested only with *FTL: Advanced Edition*, GOG version 1.6.13. Compatibility with earlier editions and other builds may vary.

## Getting started

1. Open `FTLSaveManager.app` on macOS or run `FTLSaveManager` from its bundle directory on Linux. On Windows, open `FTLSaveManager.exe`. See [Downloading and building desktop packages](#downloading-and-building-desktop-packages).
2. On first launch, confirm the default save archive folder or choose another. The app creates `Autosaves` inside the folder you select. In **Settings → Paths**, select your active `continue.sav`. If it's missing, resume or start a run in FTL, then use **Save & Quit** to create it.
3. Set the path to the game's `ftl.dat` for ship art, crew portraits, and ship layouts. If the path is blank, the app checks common installation folders. If discovery fails on startup, a prompt offers to open the Paths tab. Use Settings for custom locations, including OneDrive and custom Steam libraries.

## Install and archive locations

The app can run from any folder, including OneDrive. These are suggested install locations and the archive defaults on a fresh setup.

| OS | Suggested app location | Default archive folder |
| --- | --- | --- |
| macOS | `/Applications/FTLSaveManager.app` | `~/Library/Application Support/FasterThanLight/Saves` |
| Windows | `%LOCALAPPDATA%\Programs\FTL Save Manager` | `Documents\My Games\FasterThanLight\Saves` (uses your Windows Documents location) |
| Linux | `~/.local/opt/ftl-save-manager` | `$XDG_DATA_HOME/FasterThanLight/Saves` (typically `~/.local/share/FasterThanLight/Saves`) |

Use **Settings → Paths** to change the archive folder, including to a OneDrive folder. Existing settings keep their configured archive path.

## Installing and launching with FTL

The launchers below open both apps when you use the shortcut or script. Starting FTL from its usual game icon or the storefront's Play button does not run these launchers.

### macOS

1. Unzip the macOS package in Finder and drag `FTLSaveManager.app` into **Applications**, or move it to your preferred folder. Double-click it to open it.
2. In **Shortcuts**, create a shortcut named **Launch FTL + FSM** with two **Open App** actions. Select **FTLSaveManager** for the first and **FTL Advanced Edition** for the second.
3. Select the shortcut and choose **File → Add to Dock**. [Apple Shortcuts guide](https://support.apple.com/en-ie/guide/shortcuts-mac/-apd163eb9f95/mac)

### Windows

1. Extract or copy the entire Windows bundle to your install folder. Open `FTLSaveManager.exe` from there.
2. For GOG Galaxy, use `LaunchFTLwithFSM.bat` beside `FTLSaveManager.exe`. If your bundle does not include it, copy [`app/LaunchFTLwithFSM.bat`](app/LaunchFTLwithFSM.bat) there. Edit the Galaxy executable path and the game install path in the batch file to match your machine.
3. Run `LaunchFTLwithFSM.bat` to start both apps. You can put a shortcut to the batch file on your desktop. If you use another storefront, replace the final `start` line with your usual FTL launch command.

### Linux

1. Extract or copy the entire Linux bundle to your install folder and run its `FTLSaveManager` executable.
2. To start both apps, save the following as `launch-ftl-with-fsm.sh`. Adjust the manager path if you installed it elsewhere. Replace the last line with your usual FTL launch command. The example uses a GOG install with a `start.sh` script.

```sh
#!/bin/sh
"$HOME/.local/opt/ftl-save-manager/FTLSaveManager" &
exec "$HOME/GOG Games/FTL Faster Than Light/start.sh"
```

3. Run `chmod +x launch-ftl-with-fsm.sh`, then run `./launch-ftl-with-fsm.sh`. You can also point a desktop launcher named **Launch FTL + FSM** at the script.

## Managing saves

- **Quick Save** copies the active save into the selected folder using the name you entered. **Save As** prompts for a name and uses the same selected folder.
- **Autosaves** run while the manager is open. The manager checks the active file for changes, waits for the configured minimum interval between autosaves, and keeps recent snapshots in `Autosaves`.
- **Search and filters** help find archived runs by filename, folder, or parsed save details. Select a run to see its details and open **Ship Layout** when layout data is available.
- **Crew stats** appear when you hover over a crew member in the save details. The tooltip shows saved health, skill XP, and run counters such as repairs and combat kills.
- **Load** replaces the active `continue.sav` with the selected archive copy. Close FTL before restoring a run, then reopen it and choose **Continue**. With **Create Backup Before Loading Save** enabled, the manager first copies the current active save to a `PreLoad_*.sav` file in `Autosaves`.

The app creates `Autosaves` when you first open a save archive. Manual saves go directly in **Save Archive Root** by default. Choose `.` in a folder selector to use the archive root. You can select an existing folder or type a new folder name when saving. **Move** also lets you create a folder explicitly.

```text
Save Archive Root/
├── My Run_<timestamp>.sav       (manual save)
├── Autosaves/                   (created by the app)
│   ├── <run>_<timestamp>.sav    (autosave)
│   └── PreLoad_<timestamp>.sav  (backup before restore)
└── <folder you choose>/         (optional)
    └── <saved run>.sav
```

Existing folders and saves remain available. If a saved default folder is missing from the archive, the app uses the archive root. Change **Save Archive Root** in **Settings → Paths** to use another location. Existing saves stay at the previous location until you move them. Regular autosaves and pre-load backups have separate retention limits in Settings.

## Running from source

Use Python with Tkinter available. Pillow enables higher-quality thumbnails and the full ship art view.

```sh
python -m pip install Pillow
python -m src
```

On Ubuntu, install Tk and create a virtual environment:

```sh
sudo apt install python3-tk python3-venv
python3 -m venv .venv
.venv/bin/python -m pip install Pillow
.venv/bin/python -m src
```

On Linux, the default active save path is `$XDG_DATA_HOME/FasterThanLight/continue.sav` (usually `~/.local/share/FasterThanLight/continue.sav`).

On macOS, use Homebrew Python 3.13 and its Tk package:

```sh
brew install python-tk@3.13
python3.13 -m venv .venv-macos
.venv-macos/bin/python -m pip install Pillow
.venv-macos/bin/python -m src
```

## Downloading and building desktop packages

Check [GitHub Releases](https://github.com/magicaljose/ftl-save-manager/releases) for a package for your OS. Extract the full package and open the app listed below. To build from source, clone the repository or download its source ZIP. Use the checkout that contains the version you want and run the commands from the repository root on the target operating system.

### Windows

If a Windows ZIP is available on [GitHub Releases](https://github.com/magicaljose/ftl-save-manager/releases), extract the whole ZIP and double-click `FTLSaveManager.exe` inside the extracted folder.

To build from source:

1. Install Python 3 for Windows with Tcl/Tk and pip.
2. Double-click `build.bat` in the source folder, or run `build.bat` in Command Prompt to see the build output. The script creates its own Python environment and installs the build dependencies.
3. Open `dist\FTLSaveManager\FTLSaveManager.exe`. Keep the entire `FTLSaveManager` folder together when moving or sharing it.

### macOS

With Homebrew installed, run in Terminal:

```sh
brew install python-tk@3.13
python3.13 -m venv .venv-macos
.venv-macos/bin/python -m pip install -r requirements-build.txt
.venv-macos/bin/python build_app.py
open dist/FTLSaveManager.app
```

You can move `FTLSaveManager.app` to `/Applications`.

### Linux

On Ubuntu, run:

```sh
sudo apt update
sudo apt install python3-tk python3-venv binutils
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-build.txt
.venv/bin/python build_app.py
./dist/FTLSaveManager/FTLSaveManager
```

Keep the entire `dist/FTLSaveManager/` folder together. For Linux distribution, build on the oldest release you intend to support so the bundle uses that release's glibc baseline.

The packages include fallback artwork.

Settings and metadata use per-user directories. On macOS these are under `~/Library/Application Support` and `~/Library/Caches`. On Linux they use the XDG config and cache directories. On Windows they use AppData, and settings from an existing `app/config.json` are copied on first launch.

## Source layout

The Python package lives in [`src/`](src/). The standalone [asset extraction utility](tools/asset_extract.py) lives in `tools/`.

| Files | Role |
| --- | --- |
| `main.py`, `settings_dialog.py`, `config.py` | Desktop UI, polling, and settings |
| `save_manager.py` | Archive scanning, save copies, restores, and retention |
| `save_metadata.py`, `save_systems.py` | Save metadata, its cache, and installed ship systems |
| `ftl_archive.py` | Reading assets from the game's data archive |
| `ship_layout.py`, `ship_art.py`, `layout_window.py` | Ship blueprint parsing, artwork, and the interactive layout window |
