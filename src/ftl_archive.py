"""ftl_archive.py - read-only access to files inside FTL's ftl.dat archive.

The same PKG container the game itself reads (all integers big-endian):

    header (16 bytes)   "PKG\\n", u16 header_size, u16 entry_size (20),
                        u32 entry_count, u32 string_table_size
    entries             entry_count * 20 bytes:
                        u32 name_hash, u32 name_offset, u32 data_offset,
                        u32 data_size, u32 unpacked_size
    string table        right after the entries; name_offset is relative to
                        it; names are NUL-terminated, '/'-separated paths

Only the index is read when the archive is opened (a few dozen KB).  A file's
bytes are read on request, and the archive is closed again straight away so
the game can be running at the same time.  Nothing here ever writes.
"""

import struct
from pathlib import Path
import sys

from .platform_paths import additional_game_dirs

# Where the game commonly lives on Windows.  Only used when no path is set.
CANDIDATE_DIRS = (
    r"C:\Program Files (x86)\Steam\steamapps\common\FTL Faster Than Light",
    r"C:\Program Files\Steam\steamapps\common\FTL Faster Than Light",
    r"C:\Program Files (x86)\FTL Faster Than Light",
    r"C:\GOG Games\FTL Faster Than Light",
    r"C:\Program Files (x86)\GOG Galaxy\Games\FTL Faster Than Light",
)

CANDIDATE_FILES = (
    "Contents/Resources/ftl.dat",
    "Contents/Resources/resource.dat",
    "resources/ftl.dat",
    "resources/resource.dat",
    "ftl.dat",
    "resource.dat",
    "FTL.app/Contents/Resources/ftl.dat",
    "FTL.app/Contents/Resources/resource.dat",
    "FTL Advanced Edition.app/Contents/Resources/ftl.dat",
    "FTL Advanced Edition.app/Contents/Resources/resource.dat",
)

LINUX_CANDIDATE_FILES = (
    "data/ftl.dat",
    "data/resource.dat",
    "data/resources/ftl.dat",
    "data/resources/resource.dat",
    "game/data/ftl.dat",
    "game/data/resource.dat",
    "game/data/resources/ftl.dat",
    "game/data/resources/resource.dat",
    "game/resources/ftl.dat",
    "game/resources/resource.dat",
    "game/ftl.dat",
)

MAX_ENTRIES = 1_000_000


def find_archive(game_folder="", *, legacy_archive=""):
    """Find the archive in the selected install or in common install folders."""
    if legacy_archive:
        archive = Path(legacy_archive).expanduser()
        if archive.is_file():
            return archive

    folders = (Path(game_folder).expanduser(),) if game_folder else ()
    if not game_folder or legacy_archive:
        folders += additional_game_dirs()
        if sys.platform == "win32":
            folders += CANDIDATE_DIRS
    names = CANDIDATE_FILES
    if sys.platform.startswith("linux"):
        names = LINUX_CANDIDATE_FILES + names
    for folder in folders:

        for name in names:

            candidate = Path(folder) / name

            if candidate.is_file():
                return candidate

    return None


class FtlArchive:

    def __init__(self, path):

        self.path = Path(path)

        # name -> (data_offset, data_size, unpacked_size)
        self.entries = self._read_index()

    def _read_index(self):

        with open(self.path, "rb") as f:

            header = f.read(16)

            if len(header) < 16:
                raise ValueError("file is too short to be an FTL archive")

            magic, header_size, entry_size, count, string_size = (
                struct.unpack(">4sHHII", header)
            )

            if magic != b"PKG\n":
                raise ValueError("not an FTL archive (no PKG header)")

            if entry_size != 20 or count > MAX_ENTRIES:
                raise ValueError("unexpected archive layout")

            f.seek(header_size)

            table = f.read(count * entry_size)
            strings = f.read(string_size)

        if len(table) < count * entry_size or len(strings) < string_size:
            raise ValueError("archive index is truncated")

        entries = {}

        for i in range(count):

            (_hash, name_off, data_off, size, unpacked) = (
                struct.unpack_from(">5I", table, i * entry_size)
            )

            end = strings.find(b"\0", name_off)

            if end < 0:
                continue

            name = strings[name_off:end].decode("utf-8", "replace")

            entries[name] = (data_off, size, unpacked)

        return entries

    def has(self, name):

        return name in self.entries

    def read(self, name):
        """The file's bytes, or None if it is missing, stored compressed
        (never seen in ftl.dat) or cut short."""

        entry = self.entries.get(name)

        if entry is None:
            return None

        offset, size, unpacked = entry

        if size != unpacked:
            return None

        with open(self.path, "rb") as f:

            f.seek(offset)

            data = f.read(size)

        if len(data) != size:
            return None

        return data
