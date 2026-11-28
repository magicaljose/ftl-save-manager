"""save_metadata.py - lightweight, metadata-only reader for FTL continue.sav files.

Layout ported from whiskeythecat/ftl_twitch parser.py (itself derived from
Vhati's FTL Profile Editor).  All values are little-endian int32; strings are
int32 length + UTF-8 bytes; bools are int32 (0 / non-zero).

Header (what we read):
    int   file_format
    bool  random_native        (only when file_format == 11)
    bool  advanced             (only when file_format != 2)
    int   difficulty           (0 easy, 1 normal, 2+ hard)
    int   total_ships_defeated
    int   total_beacons_explored
    int   total_scrap_collected
    int   total_crew_hired
    str   ship_name            (player-assigned)
    str   blueprint_id         (e.g. PLAYER_SHIP_CIRCLE_2)
    int   sector               (see SECTOR_BASE below)
    4 bytes unknown
    int   state_var_count ; then count * (str name, int value)
Player ship block:
    str blueprint, str ship_name, str gfx_name
    int starting_crew_count ; count * (str race, str name)
    bool hostile, int jump_charge_ticks, bool jumping, int jump_anim_ticks
    int hull, int fuel, int drone_parts, int missiles, int scrap
    int crew_count ; then count * crew record (see below)   [we stop here]

Crew record - the CURRENT crew (the starting-crew list above is only who the
run began with).  Worked out from a real format-11 save and checked against
the in-game crew list; every record in it matched:
    str name, str race
    bool enemy_boarding_drone, int health
    int x, int y, int room_id, int room_square        (skipped)
    bool player_controlled
    int clone_ready, int death_order                  (skipped)
    int tint_count ; tint_count * int tint_index      (variable length)
    42 more int32 (skills, stats, timers)
So a record is name + race + (52 + tint_count) * 4 bytes, plus a few extra
int32 for some races: crystal records end with 3 more (50000, 50000, 0 in the
saves seen - probably lockdown-ability timers).  Human, mantis, engi, rock
and energy records have none.  Records are packed back to back, so for every
record but the last the start of the next one is checked and, if the
expected extras do not land on a plausible record, searched for.

Never raises on bad input from parse_header(); it returns None instead, so
callers can fall back to folder-name / mtime naming.
"""
from __future__ import annotations

import json
import os
import re
import struct
import threading
from dataclasses import dataclass, asdict, field
from typing import Optional

# Only formats we have seen documented.  Others are rejected rather than
# guessed at; extend after testing real saves.
KNOWN_FORMATS = {11}

# Confirmed against a real save: raw value 8 == "Sector 8" in game, so the
# stored value is already the displayed sector number (no offset).
SECTOR_BASE = 0  # displayed = raw + SECTOR_BASE

DIFFICULTY = {0: "Easy", 1: "Normal"}  # anything >= 2 -> Hard

# Blueprint stem -> display class.  VERIFY against data/blueprints.xml and
# dlcBlueprints.xml in ftl.dat (see unpack note in the report).
SHIP_CLASSES = {
    "HARD": "Kestrel Cruiser",
    "FED": "Federation Cruiser",
    "STEALTH": "Stealth Cruiser",
    "MANTIS": "Mantis Cruiser",
    "CIRCLE": "Engi Cruiser",
    "ENERGY": "Zoltan Cruiser",
    "JELLY": "Slug Cruiser",
    "ROCK": "Rock Cruiser",
    "CRYSTAL": "Crystal Cruiser",
    "ANAEROBIC": "Lanius Cruiser",
}
SHORT_NAMES = {
    "Kestrel Cruiser": "Kestrel", "Federation Cruiser": "Federation",
    "Stealth Cruiser": "Stealth", "Mantis Cruiser": "Mantis",
    "Engi Cruiser": "Engi", "Zoltan Cruiser": "Zoltan", "Slug Cruiser": "Slug",
    "Rock Cruiser": "Rock", "Crystal Cruiser": "Crystal",
    "Lanius Cruiser": "Lanius",
}
_BP_RE = re.compile(r"^PLAYER_SHIP_([A-Z]+)(?:_(\d+))?$")
_LAYOUT = {None: "A", "2": "B", "3": "C"}

HEADER_READ_BYTES = 64 * 1024  # state vars make the header variable length

# Crew-list sanity limits.  Anything outside them means the layout does not
# match this save, so crew is reported as unknown (None) instead of guessed.
MAX_CREW_RECORDS = 32
MAX_TINTS = 16
_CREW_TAIL_INTS = 42      # fixed ints after the tint list in a crew record
CREW_SKILLS = ("Piloting", "Engines", "Shields", "Weapons", "Repair", "Combat")
CREW_COUNTERS = ("Repairs completed", "Combat kills", "Piloted evasions",
                 "Jumps survived", "Skill masteries earned")

# Extra int32 at the end of a record, by race (seen in real saves).  Races not
# listed are assumed to have none, and are re-aligned by search if that is wrong.
_CREW_EXTRA_INTS = {"crystal": 3}
MAX_CREW_EXTRA_INTS = 8
_RACE_RE = re.compile(r"^[A-Za-z0-9_]+$")

# Drone "crew" (sprite names in ftl.dat) are not shown as crew members.
DRONE_RACES = frozenset({"battle", "repair", "boarder", "boarder_ion"})


@dataclass
class CrewMember:
    name: str
    race: str                # "human", "engi", "mantis", "rock", "energy", ...
    health: int = 0
    skills: dict[str, int] = field(default_factory=dict)
    counters: dict[str, int] = field(default_factory=dict)


@dataclass
class SaveMeta:
    ship_class: str          # "Engi Cruiser" or raw blueprint id if unknown
    layout: str              # "A" / "B" / "C" / "?"
    sector: int
    difficulty: str          # Easy / Normal / Hard
    ship_name: str = ""
    gfx_name: str = ""       # picture id, e.g. "circle_cruiser_2" (img/ship/<id>_base.png)
    blueprint_id: str = ""
    scrap: Optional[int] = None
    hull: Optional[int] = None
    fuel: Optional[int] = None
    missiles: Optional[int] = None
    drone_parts: Optional[int] = None
    file_format: int = 0
    advanced: bool = True
    # Current crew.  None = could not be read; [] = read, nobody aboard.
    crew: Optional[list] = None

    def __post_init__(self):
        # The JSON cache stores crew as plain dicts.
        if self.crew is not None:
            self.crew = [
                c if isinstance(c, CrewMember) else CrewMember(**c)
                for c in self.crew
            ]

    def label(self) -> str:

        layout = (
            f" {self.layout}"
            if self.layout != "?"
            else ""
        )

        return (
            f"{self.ship_class}{layout}"
        )

    def compact(self) -> str:

        short = SHORT_NAMES.get(
            self.ship_class,
            self.ship_class
        )

        layout = (
            f"_{self.layout}"
            if self.layout != "?"
            else ""
        )

        return (
            f"{short}{layout}"
        )

    def search_text(self) -> str:
        return " ".join((self.ship_class, self.layout, f"sector {self.sector}",
                         self.difficulty, self.ship_name)).lower()


class _Reader:
    def __init__(self, data: bytes):
        self.d, self.p = data, 0

    def int(self) -> int:
        v = struct.unpack_from("<i", self.d, self.p)[0]
        self.p += 4
        return v

    def bool(self) -> bool:
        return self.int() != 0

    def skip(self, n: int) -> None:
        if self.p + n > len(self.d):
            raise ValueError("truncated")
        self.p += n

    def str(self) -> str:
        n = self.int()
        if n < 0 or n > 512 or self.p + n > len(self.d):
            raise ValueError("bad string length")
        s = self.d[self.p:self.p + n].decode("utf-8")
        self.p += n
        return s


def _plausible_record_start(data: bytes, p: int) -> bool:
    """True if a crew record (name, race, flags) plausibly starts at p."""
    try:
        n = struct.unpack_from("<i", data, p)[0]
        if not 1 <= n <= 64:
            return False
        if not data[p + 4:p + 4 + n].decode("utf-8").isprintable():
            return False
        q = p + 4 + n
        m = struct.unpack_from("<i", data, q)[0]
        if not 1 <= m <= 24:
            return False
        if not _RACE_RE.match(data[q + 4:q + 4 + m].decode("ascii")):
            return False
        q += 4 + m
        boarding_drone, health = struct.unpack_from("<2i", data, q)
        player_controlled = struct.unpack_from("<i", data, q + 24)[0]
        return (boarding_drone in (0, 1) and player_controlled in (0, 1)
                and -1000 <= health <= 5000)
    except (struct.error, UnicodeDecodeError):
        return False


def _skip_to_next_crew(r: _Reader, race: str) -> None:
    """Advance past any extra ints after a record to where the next starts."""
    expected = _CREW_EXTRA_INTS.get(race, 0)
    tries = [expected] + [e for e in range(MAX_CREW_EXTRA_INTS + 1)
                          if e != expected]
    for extra in tries:
        if _plausible_record_start(r.d, r.p + 4 * extra):
            r.p += 4 * extra
            return
    raise ValueError("next crew record not found")


def _read_crew(r: _Reader) -> list:
    """Read the player ship's crew list.  Raises ValueError if it does not
    look right.  Returns the crew actually aboard: living, player-controlled,
    and not a drone."""
    count = r.int()
    if not 0 <= count <= MAX_CREW_RECORDS:
        raise ValueError("implausible crew count")
    crew = []
    for index in range(count):
        name = r.str()
        race = r.str()
        if not _RACE_RE.match(race):
            raise ValueError("implausible race")
        boarding_drone = r.bool()
        health = r.int()
        r.skip(16)                      # x, y, room id, room square
        player_controlled = r.bool()
        r.skip(8)                       # clone ready, death order
        tints = r.int()
        if not 0 <= tints <= MAX_TINTS:
            raise ValueError("implausible tint count")
        r.skip(4 * (tints + 3))        # tints, mind control flag, saved room position
        skills = {name: r.int() for name in CREW_SKILLS}
        r.skip(4)                      # sex flag
        counters = {name: r.int() for name in CREW_COUNTERS}
        r.skip(4 * (_CREW_TAIL_INTS - 4 - len(skills) - len(counters)))
        if index < count - 1:
            _skip_to_next_crew(r, race)
        if (boarding_drone or not player_controlled or health <= 0
                or race in DRONE_RACES):
            continue
        crew.append(CrewMember(name=name, race=race, health=health,
                               skills=skills, counters=counters))
    return crew


def decode_blueprint(bp: str) -> tuple[str, str]:
    m = _BP_RE.match(bp)
    if not m:
        return bp, "?"
    cls = SHIP_CLASSES.get(m.group(1), bp)
    layout = _LAYOUT.get(m.group(2), "?") if cls != bp else "?"
    return cls, layout


def parse_bytes(data: bytes) -> Optional[SaveMeta]:
    """Parse metadata from the first bytes of a continue.sav. None on failure."""
    try:
        r = _Reader(data)
        fmt = r.int()
        if fmt not in KNOWN_FORMATS:
            return None
        if fmt == 11:
            r.bool()  # random_native
        advanced = True if fmt == 2 else r.bool()
        diff_raw = r.int()
        if not 0 <= diff_raw <= 10:
            return None
        for _ in range(4):  # defeated, beacons, scrap collected, crew hired
            r.int()
        run_ship_name = r.str()
        blueprint = r.str()
        sector_raw = r.int()
        sector = sector_raw + SECTOR_BASE
        if not 0 <= sector <= 20:
            return None
        cls, layout = decode_blueprint(blueprint)
        meta = SaveMeta(
            ship_class=cls, layout=layout, sector=sector,
            difficulty=DIFFICULTY.get(diff_raw, "Hard"),
            ship_name=run_ship_name, blueprint_id=blueprint,
            file_format=fmt, advanced=advanced,
        )
        # Nice-to-have fields: failure here must not lose the required ones.
        try:
            r.skip(4)  # unknown
            for _ in range(r.int()):  # state vars
                r.str()
                r.int()
            r.str(); r.str()  # blueprint, ship name
            gfx = r.str()
            if _RACE_RE.match(gfx):
                meta.gfx_name = gfx
            for _ in range(r.int()):   # starting crew
                r.str(); r.str()
            r.bool(); r.int(); r.bool(); r.int()
            meta.hull, meta.fuel = r.int(), r.int()
            meta.drone_parts, meta.missiles, meta.scrap = r.int(), r.int(), r.int()
            try:
                meta.crew = _read_crew(r)
            except (ValueError, struct.error, UnicodeDecodeError):
                meta.crew = None
        except (ValueError, struct.error, UnicodeDecodeError):
            pass
        return meta
    except (ValueError, struct.error, UnicodeDecodeError):
        return None


def parse_file(path: str) -> Optional[SaveMeta]:
    try:
        with open(path, "rb") as f:
            return parse_bytes(f.read(HEADER_READ_BYTES))
    except OSError:
        return None


_ILLEGAL = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def sanitize(name: str) -> str:
    return _ILLEGAL.sub("_", name).strip(" .")


def build_filename(meta: Optional[SaveMeta], stamp: str, fallback_prefix: str,
                   style: str = "readable") -> str:
    """stamp like 2026-11-15_223911.  fallback_prefix e.g. 'Autosave' or 'Engi_2'."""
    if meta is None:
        return sanitize(f"{fallback_prefix}_{stamp}") + ".sav"
    base = meta.label() if style == "readable" else meta.compact()
    sep = " - " if style == "readable" else "_"
    return sanitize(f"{base}{sep}{stamp}") + ".sav"


# Bump whenever the parser, SHIP_CLASSES or SaveMeta fields change so stale
# cached results are discarded instead of served.
CACHE_VERSION = 5

# Windows "cloud-only" OneDrive placeholders: reading them would download the
# file just to label it.  (RECALL_ON_OPEN | RECALL_ON_DATA_ACCESS)
_CLOUD_ONLY = 0x00040000 | 0x00400000


class MetaCache:
    """(path, mtime_ns, size)-keyed cache with a JSON index on disk.

    Keys are paths relative to `root` so the library survives being moved.
    Failed parses are cached too, so a corrupt file is not re-read on every
    refresh.  Cloud-only OneDrive placeholders are skipped (not read, not
    cached) and simply show no metadata until they are available locally.
    """

    def __init__(self, root: str, index_path: Optional[str] = None):
        self.root = str(root)
        self.index_path = str(index_path) if index_path else os.path.join(
            self.root, ".meta_cache.json")
        self._lock = threading.Lock()
        self._data: dict[str, dict] = {}
        self._dirty = False
        try:
            with open(self.index_path, "r", encoding="utf-8") as f:
                blob = json.load(f)
            if isinstance(blob, dict) and blob.get("version") == CACHE_VERSION:
                self._data = blob.get("entries", {})
        except (OSError, ValueError):
            self._data = {}

    def _key(self, path) -> str:
        return os.path.relpath(str(path), self.root).replace("\\", "/")

    def get(self, path) -> Optional[SaveMeta]:
        path = str(path)
        try:
            st = os.stat(path)
        except OSError:
            return None
        k = self._key(path)
        with self._lock:
            e = self._data.get(k)
        if e and e["mtime_ns"] == st.st_mtime_ns and e["size"] == st.st_size:
            try:
                return SaveMeta(**e["meta"]) if e["meta"] else None
            except TypeError:
                pass  # stale schema: fall through and reparse
        if getattr(st, "st_file_attributes", 0) & _CLOUD_ONLY:
            return None
        meta = parse_file(path)
        self.put(path, meta, st)
        return meta

    def put(self, path, meta: Optional[SaveMeta], st=None) -> None:
        path = str(path)
        st = st or os.stat(path)
        with self._lock:
            self._data[self._key(path)] = {
                "mtime_ns": st.st_mtime_ns, "size": st.st_size,
                "meta": asdict(meta) if meta else None,
            }
            self._dirty = True

    def rename(self, old, new) -> None:
        with self._lock:
            e = self._data.pop(self._key(old), None)
            if e:
                self._data[self._key(new)] = e
                self._dirty = True

    def forget(self, path) -> None:
        with self._lock:
            if self._data.pop(self._key(path), None) is not None:
                self._dirty = True

    def retain(self, paths) -> None:
        """Drop entries for files that no longer exist in the library."""
        keep = {self._key(p) for p in paths}
        with self._lock:
            stale = [k for k in self._data if k not in keep]
            for k in stale:
                del self._data[k]
            if stale:
                self._dirty = True

    def flush(self) -> None:
        with self._lock:
            if not self._dirty:
                return
            tmp = self.index_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"version": CACHE_VERSION, "entries": self._data}, f)
            os.replace(tmp, self.index_path)
            self._dirty = False
