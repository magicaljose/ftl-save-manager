"""asset_extract.py - list or extract files from FTL's ftl.dat (PKG archive).

Usage (run on the machine that has the game):

    python tools/asset_extract.py ftl.dat --list
    python tools/asset_extract.py ftl.dat
    python tools/asset_extract.py ftl.dat -o crew_out -p img/people/ -p img/crew/

Format (all integers big-endian), worked out from a real ftl.dat header:

    header (16 bytes)   "PKG\\n", u16 header_size, u16 entry_size (20),
                        u32 entry_count, u32 string_table_size
    entries             entry_count * 20 bytes:
                        u32 name_hash, u32 name_offset, u32 data_offset,
                        u32 data_size, u32 unpacked_size
    string table        starts right after the entries; name_offset is
                        relative to it; names are NUL-terminated paths

In the sample every entry had data_size == unpacked_size, so files are stored
uncompressed.  If a size ever differs this script skips that file and says so
rather than writing garbage.

Only reads the archive; never modifies it.
"""
import argparse
import struct
import sys
from pathlib import Path

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def read_index(f):
    header = f.read(16)
    if len(header) < 16:
        raise SystemExit("File is too short to be an FTL archive.")

    magic, header_size, entry_size, count, string_size = struct.unpack(
        ">4sHHII", header
    )

    if magic != b"PKG\n":
        raise SystemExit("Not an FTL .dat archive (missing PKG header).")

    if entry_size != 20:
        raise SystemExit(f"Unexpected entry size {entry_size}; expected 20.")

    f.seek(header_size)
    table = f.read(count * entry_size)
    strings = f.read(string_size)

    if len(table) < count * entry_size or len(strings) < string_size:
        raise SystemExit("Archive index is truncated.")

    entries = []

    for i in range(count):

        (_hash, name_off, data_off, size, unpacked) = struct.unpack_from(
            ">5I", table, i * entry_size
        )

        end = strings.index(b"\0", name_off)
        name = strings[name_off:end].decode("utf-8", "replace")

        entries.append((name, data_off, size, unpacked))

    return entries


def safe_target(out_dir, name):
    """Join name under out_dir, refusing anything that escapes it."""

    if name.startswith(("/", "\\")) or ":" in name:
        return None

    parts = name.replace("\\", "/").split("/")

    if ".." in parts:
        return None

    return out_dir.joinpath(*parts)


def main():

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("archive", help="path to ftl.dat")
    ap.add_argument("-o", "--out", default="extracted", help="output folder")
    ap.add_argument(
        "-p", "--prefix", action="append",
        help="only files whose path starts with this (repeatable); "
             "default img/people/"
    )
    ap.add_argument("--list", action="store_true",
                    help="list matching files, extract nothing")
    ap.add_argument("--all", action="store_true",
                    help="match every file (ignores --prefix)")
    args = ap.parse_args()

    prefixes = tuple(args.prefix or ["img/people/"])

    with open(args.archive, "rb") as f:

        entries = read_index(f)

        chosen = [
            e for e in entries
            if args.all or e[0].startswith(prefixes)
        ]

        chosen.sort(key=lambda e: e[0])

        if args.list:

            for name, _off, size, _unp in chosen:
                print(f"{size:>10}  {name}")

            print(f"\n{len(chosen)} of {len(entries)} files match")

            return

        out_dir = Path(args.out)
        written = skipped = 0

        for name, off, size, unpacked in chosen:

            target = safe_target(out_dir, name)

            if target is None:
                print("skipped (unsafe path):", name)
                skipped += 1
                continue

            if size != unpacked:
                print("skipped (stored compressed?):", name)
                skipped += 1
                continue

            f.seek(off)
            data = f.read(size)

            if len(data) != size:
                print("skipped (archive truncated):", name)
                skipped += 1
                continue

            if name.lower().endswith(".png") and not data.startswith(PNG_SIGNATURE):
                print("warning: not a PNG signature:", name)

            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            written += 1

        print(f"Extracted {written} files to {out_dir.resolve()}"
              + (f" ({skipped} skipped)" if skipped else ""))


if __name__ == "__main__":
    sys.exit(main())
