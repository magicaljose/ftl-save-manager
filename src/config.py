import json
import sys
from pathlib import Path

from .platform_paths import default_active_save, default_archive_root, user_storage

RESOURCE_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = Path(sys.executable).parent if getattr(sys, "frozen", False) else RESOURCE_DIR
LEGACY_DIR = PROJECT_DIR if PROJECT_DIR.name.lower() == "app" else PROJECT_DIR / "app"
BASE_DIR, CACHE_DIR = user_storage()
CONFIG_FILE = BASE_DIR / "config.json"
IMAGES_DIR = RESOURCE_DIR / "assets" / "images"

if sys.platform == "win32" and getattr(sys, "frozen", False) and not IMAGES_DIR.is_dir():
    IMAGES_DIR = PROJECT_DIR / "images"

APP_ICON = RESOURCE_DIR / "assets" / "ftl-save-manager.ico"

SHIPS_DIR = (
    IMAGES_DIR / "ships"
)

CREW_DIR = (
    IMAGES_DIR / "crew"
)

DEFAULT_CONFIG = {
    "ui_mode": "Hangar",
    "active_save_path": str(default_active_save()),
    "archive_root": str(default_archive_root()),

    # Empty means search common platform-specific install locations.
    "game_folder": "",

    "default_folder": ".",

    "autosaves_enabled": True,
    "profile_autobackup_enabled": False,
    "max_autosaves": 20,
    "max_preload_backups": 20,
    "check_interval_seconds": 60,
    "minimum_autosave_interval_seconds": 600,

    "backup_before_load": True,

    # "readable": Engi Cruiser B - Sector 5 - 2026-11-15_223911.sav
    # "compact":  Engi_B_Sector5_2026-11-15_223911.sav


    "window_width": 1100,
    "window_height": 750,
    "window_x": 100,
    "window_y": 100
}


def _merge_defaults(user_config):

    merged = DEFAULT_CONFIG.copy()

    merged.update(user_config)
    merged.pop("profile_path", None)

    # Show the inferred install folder while preserving custom file overrides
    # until the user changes the folder in Settings.
    if "game_folder" not in user_config:
        executable = (user_config.get("game_executable_path") or "").strip()
        archive = (user_config.get("ftl_dat_path") or "").strip()
        if archive or executable:
            path = Path(archive or executable)
            folder = next(
                (part for part in (path, *path.parents) if part.suffix.lower() == ".app"),
                path.parent,
            )
            while folder.name.casefold() in {"resources", "data", "game"}:
                folder = folder.parent
            merged["game_folder"] = str(folder)

    return merged


def find_config_file():
    if CONFIG_FILE.is_file():
        return CONFIG_FILE
    legacy_config = LEGACY_DIR / "config.json"
    if sys.platform == "win32" and legacy_config.is_file():
        return legacy_config
    return None


def load_config():
    source = find_config_file()
    if source is None:
        save_config(DEFAULT_CONFIG)
        return DEFAULT_CONFIG.copy()

    try:

        with open(
            source,
            "r",
            encoding="utf-8"
        ) as f:

            user_config = json.load(f)

        merged = _merge_defaults(
            user_config
        )

        save_config(merged)

        return merged

    except Exception:

        save_config(
            DEFAULT_CONFIG
        )

        return DEFAULT_CONFIG.copy()


def save_config(config):
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)

    with open(
        CONFIG_FILE,
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            config,
            f,
            indent=4
        )


def update_config(**kwargs):

    config = load_config()

    config.update(kwargs)

    save_config(config)

    return config
