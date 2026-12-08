"""Per-platform storage and FTL installation defaults."""

import os
import sys
from pathlib import Path

APP_DIR = "FTL Save Manager"
XDG_APP_DIR = "ftl-save-manager"
HOME = Path.home()


def _windows_local_data():
    return Path(os.environ.get("LOCALAPPDATA") or HOME / "AppData" / "Local")


def _windows_documents():
    import ctypes
    from uuid import UUID

    # FOLDERID_Documents resolves redirects such as OneDrive folder backup.
    documents_id = UUID("FDD39AD0-238F-46AF-ADB4-6C85480369C7").bytes_le
    path = ctypes.c_void_p()
    dont_verify = 0x4000
    try:
        result = ctypes.windll.shell32.SHGetKnownFolderPath(
            documents_id, dont_verify, None, ctypes.byref(path)
        )
        if result == 0 and path.value:
            return Path(ctypes.wstring_at(path))
    finally:
        if path.value:
            ctypes.windll.ole32.CoTaskMemFree(path)
    return HOME / "Documents"


def _xdg_home(variable, default):
    path = Path(os.environ.get(variable) or default)
    return path if path.is_absolute() else default


def _xdg_data_home():
    return _xdg_home("XDG_DATA_HOME", HOME / ".local" / "share")


def user_storage():
    """Return the settings and cache directories for the current user."""
    if sys.platform == "win32":
        roaming = Path(os.environ.get("APPDATA") or HOME / "AppData" / "Roaming")
        return roaming / APP_DIR, _windows_local_data() / APP_DIR / "Cache"
    if sys.platform == "darwin":
        return HOME / "Library" / "Application Support" / APP_DIR, HOME / "Library" / "Caches" / APP_DIR

    config = _xdg_home("XDG_CONFIG_HOME", HOME / ".config")
    cache = _xdg_home("XDG_CACHE_HOME", HOME / ".cache")
    return config / XDG_APP_DIR, cache / XDG_APP_DIR


def default_active_save():
    if sys.platform == "win32":
        folder = _windows_documents() / "My Games" / "FasterThanLight"
    elif sys.platform == "darwin":
        folder = HOME / "Library" / "Application Support" / "FasterThanLight"
    else:
        folder = _xdg_data_home() / "FasterThanLight"
    return folder / "continue.sav"


def default_archive_root():
    return default_active_save().parent / "Saves"


def _windows_gog_game_dirs():
    import winreg

    key_path = r"SOFTWARE\GOG.com\Games\1207659102"
    folders = []
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            try:
                with winreg.OpenKey(hive, key_path, 0, winreg.KEY_READ | view) as key:
                    path, _ = winreg.QueryValueEx(key, "path")
            except OSError:
                continue
            if isinstance(path, str) and path.strip():
                folders.append(Path(os.path.expandvars(path.strip())))
    return tuple(dict.fromkeys(folders))


def additional_game_dirs():
    game = "FTL Faster Than Light"
    if sys.platform == "win32":
        return _windows_gog_game_dirs()
    if sys.platform == "darwin":
        steam = HOME / "Library" / "Application Support" / "Steam"
        return (
            steam / "steamapps" / "common" / game,
            Path("/Applications"),
            HOME / "Applications",
        )
    if sys.platform.startswith("linux"):
        steam_game = Path("Steam") / "steamapps" / "common" / game
        return (
            _xdg_data_home() / steam_game,
            HOME / ".local" / "share" / steam_game,
            HOME / ".steam" / "steam" / "steamapps" / "common" / game,
            HOME / ".var" / "app" / "com.valvesoftware.Steam" / ".local" / "share" / steam_game,
            HOME / "GOG Games" / game,
            HOME / "GOG Games" / "FTL Advanced Edition",
        )
    return ()
