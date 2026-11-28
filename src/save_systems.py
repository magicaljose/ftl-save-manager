"""save_systems.py - read the installed systems from an FTL save file.

The save holds one record for EVERY system type, in the order of
SYSTEM_ORDER.  A system that is not installed is a single zero (4 bytes);
an installed one is its level followed by 12 more integers.  A ship with
more than one room for a system has one extra record per extra room.

All integers are 4 bytes, little-endian; strings are a length then bytes.
Format facts checked against the parser in Vhati's ftl-profile-editor.
Handles save formats 7, 8, 9 and 11 (FTL 1.5.4 onwards).  Only reads.

To check a save from the command line:

    python -m src.save_systems continue.sav "C:\\path\\to\\ftl.dat"
"""

import struct
import sys
from dataclasses import dataclass

from .ship_layout import SYSTEM_ORDER, SYSTEM_NAMES

FORMATS = (7, 8, 9, 11)


class SaveReadError(Exception):
    """The save cannot be read; the message says why."""


@dataclass
class SystemRecord:
    type: str
    level: int          # 0 = not installed
    power: int = 0
    damage: int = 0     # damaged bars


class Reader:

    def __init__(self, data):
        self.data = data
        self.pos = 0

    def take(self, count):
        if count < 0 or self.pos + count > len(self.data):
            raise SaveReadError(f"unexpected end of data at byte {self.pos}")
        chunk = self.data[self.pos:self.pos + count]
        self.pos += count
        return chunk

    def int(self):
        return struct.unpack("<i", self.take(4))[0]

    def ints(self, count):
        return [self.int() for _ in range(count)]

    def bool(self):
        at = self.pos
        value = self.int()
        if value not in (0, 1):
            raise SaveReadError(f"expected 0 or 1 at byte {at}, got {value}")
        return value == 1

    def string(self):
        return self.take(self.int()).decode("utf-8", "replace")

    def count(self, limit):
        at = self.pos
        value = self.int()
        if not 0 <= value <= limit:
            raise SaveReadError(f"implausible count {value} at byte {at}")
        return value


def skip_crew_member(r, fmt):

    r.string()                      # name
    race = r.string()
    r.bool()                        # enemy boarding drone
    r.ints(5)                       # health, sprite x/y, room, square
    r.bool()                        # player controlled
    r.ints(2)                       # clone ready, death order
    r.ints(r.count(256))            # sprite tints
    r.bool()                        # mind controlled
    r.ints(2)                       # saved square and room
    r.ints(6)                       # skills
    r.bool()                        # male
    r.ints(5)                       # career statistics
    r.ints(6)                       # stun, boosts, clone priority, etc.

    if fmt >= 8:
        for _ in range(12):         # skill mastery flags
            r.bool()

    r.bool()                        # unknown
    r.ints(7)                       # teleport animation
    r.bool()                        # unknown

    if race == "crystal":
        r.ints(3)                   # lockdown timers


def parse_systems(data, blueprint_systems=()):
    """(blueprint id, [SystemRecord, ...]) from the bytes of a save.

    blueprint_systems is the ship's BlueprintSystem list; it is only needed
    to know which systems have more than one room."""

    r = Reader(data)

    fmt = r.int()

    if fmt not in FORMATS:
        raise SaveReadError(f"unsupported save format {fmt}")

    if fmt == 11:
        r.bool()                    # random number generator flag

    r.bool()                        # Advanced Edition enabled
    r.ints(5)                       # difficulty and run totals
    r.string()                      # ship name
    r.string()                      # blueprint id
    r.ints(2)                       # sector, unknown

    for _ in range(r.count(10000)):     # state variables
        r.string()
        r.int()

    # The player ship starts here
    blueprint_id = r.string()
    r.string()                      # ship name
    r.string()                      # graphics name

    for _ in range(r.count(64)):    # starting crew: race, name
        r.string()
        r.string()

    r.bool()                        # hostile
    r.int()                         # jump charge
    r.bool()                        # jumping
    r.int()                         # jump animation
    r.ints(5)                       # hull, fuel, drone parts, missiles, scrap

    for _ in range(r.count(64)):
        skip_crew_member(r, fmt)

    r.count(200)                    # reserve power capacity

    rooms = {}

    for s in blueprint_systems:
        rooms[s.type] = rooms.get(s.type, 0) + 1

    # The blueprint list holds each system once per room
    records = []

    for kind in SYSTEM_ORDER:

        for _ in range(max(1, rooms.get(kind, 0))):

            level = r.count(30)

            if level == 0:
                records.append(SystemRecord(kind, 0))
                continue

            fields = r.ints(12)

            records.append(SystemRecord(kind, level, fields[0], fields[1]))

    # Every ship has piloting; if not, we are reading the wrong bytes
    if not any(s.type == "pilot" and s.level for s in records):
        raise SaveReadError("no piloting system found; format mismatch")

    return blueprint_id, records


def read_installed_systems(path, blueprint_id, blueprint_systems):
    """{system type: SystemRecord} for the installed systems in the save at
    path.  Raises SaveReadError if it cannot be read reliably."""

    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as ex:
        raise SaveReadError(str(ex))

    found, records = parse_systems(data, blueprint_systems)

    if found != blueprint_id:
        raise SaveReadError(
            f"save is for {found!r}, expected {blueprint_id!r}"
        )

    installed = {}

    for record in records:
        if record.level:
            installed.setdefault(record.type, record)

    return installed


def main():

    from .ftl_archive import FtlArchive
    from .ship_layout import load_blueprints

    if len(sys.argv) != 3:
        raise SystemExit("usage: python -m src.save_systems SAVE FTL_DAT")

    with open(sys.argv[1], "rb") as f:
        data = f.read()

    blueprints = load_blueprints(FtlArchive(sys.argv[2]))

    try:
        # First pass finds the ship; the second uses its room list
        blueprint_id, _ = parse_systems(data)
        systems = blueprints.get(blueprint_id, ("", []))[1]
        blueprint_id, records = parse_systems(data, systems)
    except SaveReadError as ex:
        raise SystemExit(f"Could not read save: {ex}")

    print("Ship blueprint:", blueprint_id)

    for s in records:
        name = SYSTEM_NAMES.get(s.type, s.type)
        print(
            f"  {name:<16}"
            + (f"level {s.level}, power {s.power}, damage {s.damage}"
               if s.level else "not installed")
        )


if __name__ == "__main__":
    main()
