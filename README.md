# FTL Save Manager

A Python/Tkinter desktop app for archiving and restoring runs from *FTL: Faster Than Light*. It can take manual snapshots, autosave when FTL writes new progress to `continue.sav`, and show the ship, crew, and sector for archived runs.

**Game compatibility:** Tested only with *FTL: Advanced Edition*, GOG version 1.6.13. Compatibility with earlier editions and other builds may vary.

## Getting started

1. Open `FTLSaveManager.app` on macOS or run `FTLSaveManager` from its bundle directory on Linux. On Windows, open `FTLSaveManager.exe`. See [Downloading and building desktop packages](#downloading-and-building-desktop-packages).
2. In **Settings → Paths**, select your active `continue.sav` and the folder where you want to keep archived saves. If `continue.sav` is missing, resume or start a run in FTL, then use **Save & Quit** to create it.
3. Set the path to the game's `ftl.dat` for ship art, crew portraits, and ship layouts. If the path is blank, the app checks common installation folders. If discovery fails on startup, a prompt offers to open the Paths tab. Use Settings for custom locations, including OneDrive and custom Steam libraries.

## Install and archive locations

The app can run from any folder, including OneDrive. These are suggested install locations and the archive defaults on a fresh setup.

| OS | Suggested app location | Default archive folder |
| --- | --- | --- |
| macOS | `/Applications/FTLSaveManager.app` | `~/Library/Application Support/FTL Save Manager/Saves` |
| Windows | `%LOCALAPPDATA%\Programs\FTL Save Manager` | `%LOCALAPPDATA%\FTL Save Manager\Saves` |
| Linux | `~/.local/opt/ftl-save-manager` | `$XDG_DATA_HOME/ftl-save-manager/Saves` (defaults to `~/.local/share/ftl-save-manager/Saves`) |

Use **Settings → Paths** to change the archive folder, including to a OneDrive folder. Existing settings keep their configured archive path.

## Installing and launching with FTL

The launchers below open both apps when you use the shortcut or script. Starting FTL from its usual game icon or the storefront's Play button does not run these launchers.

### macOS

1. Unzip the macOS package in Finder and drag `FTLSaveManager.app` into **Applications**, or move it to your preferred folder. Double-click it to open it.
2. In **Shortcuts**, create a shortcut named **Play FTL** with two **Open App** actions. Select **FTLSaveManager** for the first and **FTL Advanced Edition** for the second.
3. Select the shortcut and choose **File → Add to Dock**. [Apple Shortcuts guide](https://support.apple.com/en-ie/guide/shortcuts-mac/-apd163eb9f95/mac)

### Windows

1. Extract or copy the entire Windows bundle to your install folder. Open `FTLSaveManager.exe` from there. If you built the legacy standalone version, keep its `images` folder beside the executable.
2. For GOG Galaxy, copy [`app/LaunchFTL.bat`](app/LaunchFTL.bat) beside `FTLSaveManager.exe`. Edit the Galaxy executable path and the game install path in the batch file to match your machine.
3. Run `LaunchFTL.bat` to start both apps. You can put a shortcut to the batch file on your desktop. If you use another storefront, replace the final `start` line with your usual FTL launch command.

### Linux

1. Extract or copy the entire Linux bundle to your install folder and run its `FTLSaveManager` executable.
2. To start both apps, save the following as `play-ftl.sh`. Adjust the manager path if you installed it elsewhere. Replace the last line with your usual FTL launch command. The example uses a GOG install with a `start.sh` script.

```sh
#!/bin/sh
"$HOME/.local/opt/ftl-save-manager/FTLSaveManager" &
exec "$HOME/GOG Games/FTL Faster Than Light/start.sh"
```

3. Run `chmod +x play-ftl.sh`, then run `./play-ftl.sh`. You can also point a desktop launcher at the script.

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

Use Python with Tkinter available. Run `python -m tkinter` to verify the Tk installation. Pillow enables higher-quality thumbnails and the full ship art view.

```sh
python -m pip install Pillow
python -m src
```

On Ubuntu, including Ubuntu on WSL 2, install Tk and create a virtual environment:

```sh
sudo apt install python3-tk python3-venv binutils
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-build.txt
.venv/bin/python -m src
```

For WSLg testing, run those commands inside Ubuntu and use `.venv/bin/python -m tkinter` to check that Tk opens a window on the Windows desktop. The manager defaults to the native Linux save path, `$XDG_DATA_HOME/FasterThanLight/continue.sav` (usually `~/.local/share/FasterThanLight/continue.sav`). To manage a Windows copy of FTL from WSL, select its `continue.sav` and `ftl.dat` using their paths under `/mnt/c` in **Settings → Paths**.

On macOS, test the source app with Homebrew Python 3.13 and its Tk package. The Apple Command Line Tools Python on the test Mac uses Tk 8.5.

```sh
brew install python-tk@3.13
python3.13 -m venv .venv-macos
.venv-macos/bin/python -m pip install Pillow
.venv-macos/bin/python -m src
```

## Downloading and building desktop packages

Check [GitHub Releases](https://github.com/magicaljose/ftl-save-manager/releases) for a package for your OS. Extract the full package and open the app listed below. To build from source, clone the repository or download its source ZIP. Use the checkout that contains the version you want and run the commands from the repository root on the target operating system.

### Windows

Install Python, then run in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe build_app.py
```

Open `dist\FTLSaveManager\FTLSaveManager.exe` and keep the entire `dist\FTLSaveManager` folder together. The legacy `build.bat` builds the standalone executable in `app\`.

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

### Linux and Ubuntu on WSL 2

Run inside Ubuntu. On WSL 2, keep the build checkout on Ubuntu's filesystem to preserve Linux permissions and symlinks.

```sh
sudo apt update
sudo apt install python3-tk python3-venv binutils
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-build.txt
.venv/bin/python build_app.py
./dist/FTLSaveManager/FTLSaveManager
```

Keep the entire `dist/FTLSaveManager/` folder together. On WSL 2, the window opens through WSLg. For Linux distribution, build on the oldest release you intend to support so the bundle uses that release's glibc baseline.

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
