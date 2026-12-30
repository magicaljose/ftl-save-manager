from pathlib import Path
from datetime import datetime, timezone
import hashlib
import shutil
import time
from tempfile import NamedTemporaryFile

from . import save_metadata
from .config import BASE_DIR, CACHE_DIR, DEFAULT_CONFIG, LEGACY_DIR, PROJECT_DIR

COPY_RETRY_COUNT = 3
COPY_RETRY_DELAY = 0.5

INVALID_FILENAME_CHARS = '<>:"/\\|?*'

# Backups taken before a load.  They live in the Autosaves folder but are
# pruned separately from real autosaves (see prune_group).
PRELOAD_PREFIX = "PreLoad_"


PROFILE_BACKUP_FOLDER = "Profile Backups"


def backup_profile(active_save_path, archive_root, *, only_if_changed=False):
    """Copy the FTL profile into the archive without modifying the source."""
    source = Path(active_save_path).expanduser().with_name("ae_prof.sav")
    content = source.read_bytes()
    if not content:
        raise ValueError(f"FTL profile is empty: {source}")

    folder = Path(archive_root).expanduser() / PROFILE_BACKUP_FOLDER
    if only_if_changed:
        latest = max(folder.glob("ae_prof_*.sav"), default=None)
        if latest is not None and latest.read_bytes() == content:
            return None

    folder.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H-%M-%S.%fZ")
    with NamedTemporaryFile(dir=folder, suffix=".partial", delete=False) as staged:
        temporary = Path(staged.name)
        destination = folder / f"ae_prof_{timestamp}_{temporary.stem}.sav"
        try:
            staged.write(content)
            staged.close()
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)

    return destination


def restore_profile(active_save_path, archive_root, backup_path):
    """Restore an archived profile, preserving the previous profile first."""
    if not active_save_path:
        raise ValueError("Set the FTL continue.sav location in the Paths tab.")
    folder = (Path(archive_root).expanduser() / PROFILE_BACKUP_FOLDER).resolve()
    source = Path(backup_path).expanduser().resolve()
    name = source.name.casefold()
    if source.parent != folder or not (
        name == "ae_prof.sav" or name.startswith("ae_prof_") and name.endswith(".sav")
    ):
        raise ValueError("Select an ae_prof.sav backup from the Profile Backups folder.")
    content = source.read_bytes()
    if not content:
        raise ValueError(f"FTL profile backup is empty: {source}")

    destination = Path(active_save_path).expanduser().with_name("ae_prof.sav")
    if destination.exists() and destination.stat().st_size:
        backup_profile(active_save_path, archive_root)

    temporary = None
    try:
        with NamedTemporaryFile(dir=destination.parent, suffix=".partial", delete=False) as staged:
            temporary = Path(staged.name)
            staged.write(content)
        temporary.replace(destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return destination


class SaveManager:

    def __init__(self, config):

        self.config = config

        self.active_save = Path(
            config["active_save_path"]
        )

        self.archive_root = Path(
            config["archive_root"]
        )

        self.last_hash = None
        self.last_autosave_time = 0

        self.ensure_folders()

        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        self.meta_cache = save_metadata.MetaCache(
            self.archive_root,
            CACHE_DIR / "meta_cache.json"
        )

        try:

            if self.active_save.exists():

                self.last_hash = self.compute_hash(
                    self.active_save
                )

        except Exception:
            pass

    def ensure_folders(self):
        (self.archive_root / "Autosaves").mkdir(parents=True, exist_ok=True)

    def default_save_folder(self):
        folder = self.config.get("default_folder", ".")
        return folder if folder in self.get_folders() else "."

    def timestamp(self):

        return datetime.now().strftime(
            "%Y-%m-%d_%H%M%S"
        )

    def sanitize_filename(self, name):

        name = name.strip()

        for ch in INVALID_FILENAME_CHARS:
            name = name.replace(ch, "_")

        return name

    def compute_hash(self, file_path):

        sha = hashlib.sha256()

        with open(file_path, "rb") as f:

            while True:

                chunk = f.read(65536)

                if not chunk:
                    break

                sha.update(chunk)

        return sha.hexdigest()

    def safe_copy(self, source, destination):

        last_exception = None

        for _ in range(COPY_RETRY_COUNT):

            try:

                shutil.copy2(
                    source,
                    destination
                )

                return

            except Exception as ex:

                last_exception = ex

                time.sleep(
                    COPY_RETRY_DELAY
                )

        raise last_exception

    def scan_library(self):
        return self.scan_saves(), self.get_folders()

    def scan_saves(self):

        saves = []

        for file in self.archive_root.rglob("*.sav"):

            try:

                #
                # Ignore FTL profile saves
                #
                if "ae_prof" in file.name.lower():
                    continue

                stat = file.stat()

                saves.append(
                    {
                        "name": file.name,
                        "path": file,
                        "folder": "." if file.parent == self.archive_root else file.parent.name,
                        "size_kb": round(
                            stat.st_size / 1024,
                            1
                        ),
                        "modified": datetime.fromtimestamp(
                            stat.st_mtime
                        ),
                        #
                        # SaveMeta or None. Stat-only on a cache hit;
                        # a file is parsed once, then remembered.
                        #
                        "meta": self.get_meta(file, stat)
                    }
                )

            except Exception:
                pass

        saves.sort(
            key=lambda x: x["modified"],
            reverse=True
        )

        self.meta_cache.retain(
            s["path"] for s in saves
        )

        self.meta_cache.flush()

        return saves

    def get_meta(self, path, stat=None):

        try:
            return self.meta_cache.get(path, stat)
        except Exception:
            return None

    def flush_cache(self):

        try:
            self.meta_cache.flush()
        except Exception:
            pass

    def search_saves(self, text, saves=None):

        #
        # Pass `saves` (an earlier scan_saves() result) to filter in
        # memory.  Omit it to rescan the archive first.
        #
        if saves is None:
            saves = self.scan_saves()

        tokens = text.lower().split()

        if not tokens:
            return saves

        results = []

        for save in saves:

            meta = save["meta"]

            haystack = (
                f"{save['name']} {save['folder']} "
                f"{meta.search_text() if meta else ''}"
            ).lower()

            words = set(
                haystack.replace("-", " ")
                .replace("_", " ")
                .split()
            )

            #
            # Every word must match. One-letter words (layout A/B/C)
            # must match a whole word so "b" does not hit every name.
            #
            if all(
                (t in words) if len(t) == 1 else (t in haystack)
                for t in tokens
            ):
                results.append(save)

        return results

    def active_save_details(self):
        if not self.active_save.is_file():
            return ""
        meta = save_metadata.parse_file(self.active_save)
        if meta is None:
            return "Unknown save details"
        return f"{meta.ship_class}, Layout {meta.layout}, Sector {meta.sector}"

    def suggest_manual_save_name(self):
        if not self.active_save.is_file():
            raise FileNotFoundError(f"Active save not found: {self.active_save}")
        meta = save_metadata.parse_file(self.active_save)
        return Path(save_metadata.build_filename(meta, self.timestamp())).stem

    def create_manual_save(
        self,
        save_name=None,
        folder=".",
    ):

        if not self.active_save.exists():

            raise FileNotFoundError(
                self.active_save
            )

        return self._archive_snapshot(self.archive_root / folder, save_name)

    def should_autosave(self):

        if not self.config.get(
            "autosaves_enabled",
            True
        ):
            return False

        if not self.active_save.exists():
            return False

        try:

            current_hash = self.compute_hash(
                self.active_save
            )

        except Exception:

            return False

        cooldown = self.config.get(
            "minimum_autosave_interval_seconds",
            DEFAULT_CONFIG["minimum_autosave_interval_seconds"]
        )

        now = time.time()

        if self.last_hash is None:

            self.last_hash = current_hash

            return False

        if current_hash == self.last_hash:

            return False

        if (
            now -
            self.last_autosave_time
            <
            cooldown
        ):

            return False

        self.last_hash = current_hash
        self.last_autosave_time = now

        return True

    def unique_path(self, path):

        if not path.exists():
            return path

        n = 2

        while True:

            candidate = path.with_name(
                f"{path.stem} ({n}){path.suffix}"
            )

            if not candidate.exists():
                return candidate

            n += 1

    def create_autosave(self):

        destination = self._archive_snapshot(
            self.archive_root / "Autosaves", prefix="Autosave_"
        )
        self.prune_autosaves()
        return destination

    def _archive_snapshot(self, folder, save_name=None, *, prefix=""):
        folder.mkdir(parents=True, exist_ok=True)
        stamp = self.timestamp()

        # Read metadata from the copied bytes and keep incomplete saves
        # out of library scans.
        with NamedTemporaryFile(dir=folder, suffix=".partial", delete=False) as temp:
            partial = Path(temp.name)

        try:
            self.safe_copy(self.active_save, partial)
            meta = save_metadata.parse_file(partial)

            if save_name is None:
                filename = save_metadata.build_filename(meta, stamp, prefix)
            else:
                name = self.sanitize_filename(save_name)
                if name.lower().endswith(".sav"):
                    name = name[:-4]
                name = name.rstrip(". ") or "FTL_Save"
                filename = f"{name}.sav"

            destination = self.unique_path(folder / filename)
            for attempt in range(COPY_RETRY_COUNT):
                try:
                    partial.replace(destination)
                    break
                except OSError:
                    if attempt == COPY_RETRY_COUNT - 1:
                        raise
                    time.sleep(COPY_RETRY_DELAY)
        finally:
            partial.unlink(missing_ok=True)

        try:
            self.meta_cache.put(destination, meta)
        except OSError:
            pass

        return destination

    def prune_autosaves(self):

        self.prune_group(
            is_preload=False,
            limit=self.config.get(
                "max_autosaves",
                DEFAULT_CONFIG["max_autosaves"]
            )
        )

    def prune_preload_backups(self):

        self.prune_group(
            is_preload=True,
            limit=self.config.get(
                "max_preload_backups",
                20
            )
        )

    def prune_group(self, is_preload, limit):

        #
        # Autosaves and PreLoad_ backups share the Autosaves folder
        # but are limited separately, so neither can push the other
        # out.  PreLoad_ files are ordered by the timestamp in their
        # name: a copy keeps the source file's mtime, and after a load
        # continue.sav carries the loaded file's (old) mtime.
        #
        if is_preload:
            sort_key = lambda p: p.name
        else:
            sort_key = lambda p: p.stat().st_mtime

        files = sorted(
            (
                p for p in (
                    self.archive_root /
                    "Autosaves"
                ).glob("*.sav")
                if p.name.startswith(PRELOAD_PREFIX) == is_preload
            ),
            key=sort_key,
            reverse=True
        )

        for save in files[limit:]:

            try:
                save.unlink()
                self.meta_cache.forget(save)
            except Exception:
                pass

    def create_preload_backup(self):

        if not self.active_save.exists():
            return

        filename = (
            f"{PRELOAD_PREFIX}{self.timestamp()}.sav"
        )

        destination = (
            self.archive_root /
            "Autosaves" /
            filename
        )

        self.safe_copy(
            self.active_save,
            destination
        )

        try:
            self.prune_preload_backups()
        except Exception:
            pass

    def load_save(self, save_path, *, backup_before_load=None):

        save_path = Path(save_path)

        if not save_path.exists():

            raise FileNotFoundError(
                save_path
            )

        if backup_before_load is None:
            backup_before_load = self.config.get("backup_before_load", True)
        if backup_before_load:
            self.create_preload_backup()

        self.safe_copy(
            save_path,
            self.active_save
        )

        #
        # continue.sav now holds the loaded file.  Re-baseline the
        # change detector so the monitor does not treat the load as
        # new progress and autosave a duplicate of it.
        #
        try:

            self.last_hash = self.compute_hash(
                self.active_save
            )

        except Exception:
            pass

    def delete_save(self, save_path):

        Path(save_path).unlink()

        self.meta_cache.forget(save_path)

    def rename_save(self, save_path, save_name):
        """Rename a save in its existing archive folder."""
        save_path = Path(save_path)
        if not save_path.is_file():
            raise FileNotFoundError(save_path)
        if (not save_path.parent.resolve().is_relative_to(self.archive_root.resolve())
                or save_path.suffix.lower() != ".sav"
                or save_path.resolve() == self.active_save.resolve()):
            raise ValueError("Select an archived save to rename.")

        name = self.sanitize_filename(save_name)
        if name.lower().endswith(".sav"):
            name = name[:-4]
        name = name.rstrip(". ")
        if not name:
            raise ValueError("Enter a save name.")
        if "ae_prof" in name.lower():
            raise ValueError("That name is reserved for FTL profile saves.")

        destination = save_path.with_name(f"{name}.sav")
        if destination.name == save_path.name:
            return save_path
        if destination.exists() or destination.is_symlink():
            case_only = (destination.name.casefold() == save_path.name.casefold()
                         and destination.samefile(save_path))
            if not case_only:
                raise FileExistsError(f"A save named {destination.name} already exists.")

        renamed = save_path.rename(destination)
        self.meta_cache.rename(save_path, renamed)
        return renamed

    def move_save(
        self,
        save_path,
        folder
    ):

        save_path = Path(save_path)

        new_folder = (
            self.archive_root / folder
        )

        new_folder.mkdir(
            parents=True,
            exist_ok=True
        )

        destination = (
            new_folder /
            save_path.name
        )

        if destination.resolve() == save_path.resolve():
            return save_path
        destination = self.unique_path(destination)

        moved = Path(
            shutil.move(
                str(save_path),
                str(destination)
            )
        )

        self.meta_cache.rename(
            save_path,
            moved
        )

        return moved

    def get_folders(self):

        folders = []

        for item in self.archive_root.iterdir():

            if not item.is_dir() or item.name == PROFILE_BACKUP_FOLDER:
                continue

            #
            # Hide the application's own support folder.
            #
            if item.resolve() in (PROJECT_DIR.resolve(), BASE_DIR.resolve(), LEGACY_DIR.resolve()):
                continue

            folders.append(
                item.name
            )

        return [".", *sorted(folders)]

    def create_folder(self, name):

        folder = (
            self.archive_root /
            name.strip()
        )

        folder.mkdir(
            parents=True,
            exist_ok=True
        )

        return folder

    def get_status(self):

        return {
            "save_exists":
                self.active_save.exists(),

            "archive_exists":
                self.archive_root.exists(),

            "autosaves_enabled":
                self.config.get(
                    "autosaves_enabled",
                    True
                )
        }

    def get_active_save_modified(self):

        if not self.active_save.exists():
            return "Missing"

        return datetime.fromtimestamp(
            self.active_save.stat().st_mtime
        ).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
