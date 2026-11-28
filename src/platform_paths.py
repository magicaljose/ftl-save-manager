"""Per-platform storage and FTL installation defaults."""

import os
import sys
from pathlib import Path

APP_DIR = "FTL Save Manager"
XDG_APP_DIR = "ftl-save-manager"
HOME = Path.home()


def _windows_local_data():
    return Path(os.environ.get("LOCALAPPDATA") or HOME / "AppData" / "Local")


def _xdg_data_home():
    data = Path(os.environ.get("XDG_DATA_HOME") or HOME / ".local" / "share")
    return data if data.is_absolute() else HOME / ".local" / "share"


def user_storage():
    """Return the settings and cache directories for the current user."""
    if sys.platform == "win32":
        roaming = Path(os.environ.get("APPDATA") or HOME / "AppData" / "Roaming")
        return roaming / APP_DIR, _windows_local_data() / APP_DIR / "Cache"
    if sys.platform == "darwin":
        return HOME / "Library" / "Application Support" / APP_DIR, HOME / "Library" / "Caches" / APP_DIR

    config = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config")
    cache = Path(os.environ.get("XDG_CACHE_HOME") or HOME / ".cache")
    return config / XDG_APP_DIR, cache / XDG_APP_DIR


def default_archive_root():
    """Store snapshots in per-user data independently of the app location."""
    if sys.platform == "win32":
        data = _windows_local_data() / APP_DIR
    elif sys.platform == "darwin":
        data = HOME / "Library" / "Application Support" / APP_DIR
    else:
        data = _xdg_data_home() / XDG_APP_DIR
    return data / "Saves"


def default_active_save():
    if sys.platform == "win32":
        folder = HOME / "Documents" / "My Games" / "FasterThanLight"
    elif sys.platform == "darwin":
        folder = HOME / "Library" / "Application Support" / "FasterThanLight"
    else:
        folder = _xdg_data_home() / "FasterThanLight"
    return folder / "continue.sav"


def additional_game_dirs():
    game = "FTL Faster Than Light"
    if sys.platform == "darwin":
        steam = HOME / "Library" / "Application Support" / "Steam"
        return (
            steam / "steamapps" / "common" / game,
            Path("/Applications"),
            HOME / "Applications",
        )
    if sys.platform.startswith("linux"):
        return (
            HOME / ".local" / "share" / "Steam" / "steamapps" / "common" / game,
            HOME / ".steam" / "steam" / "steamapps" / "common" / game,
            HOME / "GOG Games" / game,
        )
    return ()
