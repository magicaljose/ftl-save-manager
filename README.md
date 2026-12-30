# FTL Save Manager

A Python/Tkinter desktop app for archiving and restoring runs from *FTL: Faster Than Light*. It can take manual snapshots, autosave when FTL writes new progress to `continue.sav`, and show the ship, crew, and sector for archived runs.

**Game compatibility:** Tested only with *FTL: Advanced Edition*, GOG version 1.6.13. Compatibility with earlier editions and other builds may vary.

## Getting started

1. Open [GitHub Releases](https://github.com/magicaljose/ftl-save-manager/releases), download the package under **Assets** for your operating system and processor, then extract it and launch FTL Save Manager. On macOS, choose `arm64` for Apple Silicon or `x86_64` for Intel. You can also [run the app from source](#running-from-source) or [build a desktop package](#building-desktop-packages-from-source).
2. On first launch, confirm the default save archive folder or choose another. The app creates `Autosaves` inside the folder you select. In **Settings → Paths**, select your active `continue.sav`. If it's missing, resume or start a run in FTL, then use **Save & Quit** to create it.
3. For a custom game location, set **FTL Installation Folder** under **Settings → Paths**. The app uses it to find the launcher and the game data for ship art, crew portraits, and ship layouts. Leave it blank to check common installation locations. If the app can't find the data on startup, it offers to open the Paths tab.
4. Click **Launch FTL** next to **Settings** to start the game. See [Launching FTL](#launching-ftl) if you need to set the game path manually.

**macOS release packages:** The downloadable macOS apps are not signed with an Apple Developer ID certificate or notarized. macOS may refuse to open them. If that happens, [run FTL Save Manager from source](#running-from-source) or [build the macOS app locally](#macos).

## Install and archive locations

The app can run from any folder, including OneDrive. These are suggested install locations and the archive defaults on a fresh setup.

| OS | Suggested app location | Default archive folder |
| --- | --- | --- |
| macOS | `/Applications/FTLSaveManager.app` | `~/Library/Application Support/FasterThanLight/Saves` |
| Windows | `%LOCALAPPDATA%\Programs\FTL Save Manager` | `Documents\My Games\FasterThanLight\Saves` (uses your Windows Documents location) |
| Linux | `~/.local/opt/ftl-save-manager` | `$XDG_DATA_HOME/FasterThanLight/Saves` (typically `~/.local/share/FasterThanLight/Saves`) |

Use **Settings → Paths** to change the archive folder, including to a OneDrive folder. Existing settings keep their configured archive path.

## Launching FTL

**Launch FTL** uses the selected or auto-detected game installation. If the launcher cannot be found, the app offers to open **Settings → Paths**.

1. Under **FTL Installation Folder**, select the top-level game folder on Windows or Linux, or the FTL `.app` bundle or its containing folder on macOS. Game data can live in a subfolder such as `resources`, `game/data`, or `Contents/Resources`.
2. Click **Save**, then click **Launch FTL**.

Clear **FTL Installation Folder** and save to return to automatic detection.

## Managing saves

- **Quick Save** copies the active save into the selected folder using a name like `Lanius_B_2026-11-28_143025.sav`. **Active Save** shows the current ship, layout, and sector. **Save As** opens an editable name with the same default format as Quick Save. The app adds the `.sav` extension automatically.
- **Rename** changes the filename of one selected archived save in its current folder. The existing name is filled in for editing, and the app keeps the `.sav` extension.
- **Autosaves** run while the manager is open. The manager checks the active file for changes, waits for the configured minimum interval between autosaves, and keeps recent snapshots in `Autosaves`. Autosaves use the same default name with an `Autosave_` prefix.
- **Search and filters** help find archived runs by filename, folder, or parsed save details. Select a run to see its details and open **Ship Layout** when layout data is available.
- **Crew stats** appear when you hover over a crew member in the save details. The tooltip shows saved health, skill XP, and run counters such as repairs and combat kills.
- **Load** replaces the active `continue.sav` with the selected archive copy. Return to FTL’s main menu before restoring a run. The confirmation includes **Back up the current active save first**. It starts checked by default and creates a `PreLoad_*.sav` in `Autosaves` when an active save exists. You can change the default in **Settings → General**.

**Reloading in FTL:** You can leave the game open between save updates and restores. Choose **CONTINUE** from FTL’s main menu to load the updated save immediately.

The app creates `Autosaves` when you first open a save archive. Manual saves go directly in **Save Archive Root** by default. Choose `.` in a folder selector to use the archive root. You can select an existing folder or type a new folder name when saving. **Move** also lets you create a folder explicitly.

```text
Save Archive Root/
├── Lanius_B_<timestamp>.sav       (manual save)
├── Autosaves/                   (created by the app)
│   ├── Autosave_Lanius_B_<timestamp>.sav    (autosave)
│   └── PreLoad_<timestamp>.sav  (backup before restore)
└── <folder you choose>/         (optional)
    └── <saved run>.sav
```

Existing folders and saves remain available. If a saved default folder is missing from the archive, the app uses the archive root. Change **Save Archive Root** in **Settings → Paths** to use another location. Existing saves stay at the previous location until you move them. Regular autosaves and pre-load backups have separate retention limits in Settings.

### Backing up the FTL profile

In **Settings → Autosaves**, select **Back Up Now** to copy `ae_prof.sav` to
`Profile Backups` in your save archive. Enable **Back up automatically when the
profile changes** to check for new profile contents when the manager starts and
at the configured check interval while it is open. Profile backups have no
automatic retention limit and work independently of run autosaves.

The manager looks for `ae_prof.sav` next to the configured `continue.sav` path.
To restore a backup, close FTL, then select **Restore Profile** in the same
section and choose a file from **Profile Backups**. The manager backs up the
current profile first if it contains data.

## Main window appearance

Open **Settings → General** and choose a **Main window appearance**.

- **Hangar** is the default and shows the graphical loadout in the main window.
- **Traditional** shows the selected save's stats, crew portraits, and ship
  image with standard controls. Select **Ship Layout** below the ship image to
  open the detailed view.

Click **Save** in Settings and restart FTL Save Manager to apply the change.

## Running from source

Use Python with Tkinter available. Pillow enables higher-quality thumbnails and the full ship art view.

```sh
python -m pip install Pillow
python -m src
```

On Ubuntu, including WSL, run these commands from the repository root. The last line launches FTL Save Manager using the virtual environment.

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

## Building desktop packages from source

Clone the repository or download and extract its source ZIP. Run the build commands from the repository root on the target operating system.

### Windows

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

On Ubuntu, including Ubuntu under WSL, open a Linux terminal and change into the extracted or cloned FTL Save Manager source directory (the folder containing `build_app.py` and `requirements-build.txt`). Create `.venv` and run the build from that directory.

```sh
cd /path/to/ftl-save-manager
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

## About

Project by [magicaljose](https://github.com/magicaljose). *FTL: Faster Than Light* and its artwork are by Subset Games. FTL Save Manager loads the artwork from your installed copy of the game. Click **About** next to **Settings** to see the app version and credits.
