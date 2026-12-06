"""ship_layout.py - a player ship's rooms, doors and installed systems.

Everything comes from the game's own files (read through ftl_archive):

    data/<gfx>.txt     room geometry.  Whitespace separated tokens:
                         X_OFFSET n / Y_OFFSET n / VERTICAL n
                         ELLIPSE w h x y
                         ROOM  id x y w h          (tile units)
                         DOOR  x y roomA roomB v   (roomB -1 = outside;
                                                    v 1 = door in the
                                                    vertical wall at the
                                                    left edge of tile x,y;
                                                    v 0 = horizontal wall at
                                                    the top edge of tile x,y)
    data/blueprints.xml  <shipBlueprint name layout> <systemList> with each
                         possible system's room and start="true|false"

No Tk in here so it can be tested on its own.
"""

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

# The order of the save file's system records.  There is one for every type,
# installed or not (see save_systems.py).
SYSTEM_ORDER = (
    "shields", "engines", "oxygen", "weapons", "drones", "medbay",
    "pilot", "sensors", "doors", "teleporter", "cloaking", "artillery",
    "battery", "clonebay", "mind", "hacking",
)

SYSTEM_NAMES = {
    "shields": "Shields", "engines": "Engines", "oxygen": "Oxygen",
    "weapons": "Weapons", "drones": "Drone Control", "medbay": "Medbay",
    "pilot": "Piloting", "sensors": "Sensors", "doors": "Door Control",
    "teleporter": "Teleporter", "cloaking": "Cloaking",
    "artillery": "Artillery", "battery": "Backup Battery",
    "clonebay": "Clone Bay", "mind": "Mind Control", "hacking": "Hacking",
}

TILE = 35  # pixels per tile in the game's own art

MAX_ROOMS = 64
MAX_DOORS = 256


class LayoutUnavailable(Exception):
    """The layout for a ship cannot be built; the message says why."""


@dataclass
class Room:
    id: int
    x: int
    y: int
    w: int
    h: int


@dataclass
class Door:
    x: int
    y: int
    a: int
    b: int            # -1 = open space (airlock)
    vertical: bool    # True: sits in a vertical wall


@dataclass
class Layout:
    rooms: dict = field(default_factory=dict)   # id -> Room
    doors: list = field(default_factory=list)
    # X_OFFSET, Y_OFFSET, VERTICAL, ELLIPSE as written in the file
    extras: dict = field(default_factory=dict)


@dataclass
class BlueprintSystem:
    type: str
    room: int
    start: bool
    power: int = 0
    image: str = ""   # interior picture name (img="room_..."), if given


@dataclass
class Chassis:
    """Where the ship pictures sit (from data/<layout>.xml), in pixels."""
    image_x: int      # hull corner, relative to room tile (0, 0)
    image_y: int
    floor_x: int = 0  # floor corner, relative to the hull corner
    floor_y: int = 0


def parse_chassis(xml_text):
    """Parse data/<layout>.xml.  Only <img> and <offsets><floor> are read,
    each picked out on its own: the rest of the file does not matter.
    Raises ValueError if there is no usable <img>."""

    text = re.sub(r"<!--.*?-->", "", xml_text, flags=re.S)

    def position(tag):

        match = re.search(rf"<{tag}\b[^>]*>", text)

        if match is None:
            return None

        values = dict(re.findall(r'(\w+)\s*=\s*"([^"]*)"', match.group()))

        return int(values["x"]), int(values["y"])

    try:
        image = position("img")
        floor = position("floor") or (0, 0)
    except KeyError:
        raise ValueError("position without x and y")

    if image is None:
        raise ValueError("no <img> element")

    return Chassis(*image, *floor)


def parse_layout(text):
    """Parse a data/<gfx>.txt file.  Raises ValueError if it is malformed."""

    tokens = text.split()
    layout = Layout()
    i = 0
    arity = {"X_OFFSET": 1, "Y_OFFSET": 1, "VERTICAL": 1, "ELLIPSE": 4,
             "ROOM": 5, "DOOR": 5}

    while i < len(tokens):

        key = tokens[i]

        if key not in arity:
            # A keyword this reader does not know (or a stray value):
            # skip it rather than refuse the whole file.
            i += 1
            continue

        n = arity[key]

        try:
            nums = [int(t) for t in tokens[i + 1:i + 1 + n]]
        except ValueError:
            raise ValueError(f"bad number after {key}")

        if len(nums) != n:
            raise ValueError(f"{key} is cut short")

        i += 1 + n

        if key not in ("ROOM", "DOOR"):

            layout.extras[key] = tuple(nums)

        if key == "ROOM":

            rid, x, y, w, h = nums

            if w <= 0 or h <= 0 or len(layout.rooms) >= MAX_ROOMS:
                raise ValueError("implausible room")

            layout.rooms[rid] = Room(rid, x, y, w, h)

        elif key == "DOOR":

            x, y, a, b, v = nums

            if len(layout.doors) >= MAX_DOORS:
                raise ValueError("too many doors")

            layout.doors.append(Door(x, y, a, b, v == 1))

    if not layout.rooms:
        raise ValueError("no rooms")

    return layout


def parse_blueprints(xml_text):
    """{blueprint name: (layout name, [BlueprintSystem, ...])} for the
    player ships in data/blueprints.xml.  The file has several top-level
    elements and no root, so one is added.  A later definition of the same
    name replaces an earlier one, as in the game."""

    body = re.sub(r"<\?xml[^>]*\?>", "", xml_text)

    root = ET.fromstring("<root>" + body + "</root>")

    ships = {}

    for ship in root.iter("shipBlueprint"):

        name = ship.get("name", "")

        systems = []

        listing = ship.find("systemList")

        if listing is None:
            continue

        for node in listing:

            try:
                room = int(node.get("room", ""))
            except ValueError:
                continue

            try:
                power = int(node.get("power", "0"))
            except ValueError:
                power = 0

            systems.append(BlueprintSystem(
                node.tag, room, node.get("start", "false") == "true", power,
                node.get("img", "")
            ))

        ships[name] = (ship.get("layout", ""), systems)

    return ships


def infer_installed(systems, record_count):
    """Which blueprint systems are installed, given how many system records
    the save holds.

    Returns (installed type names, certain).  Every start="true" system is
    always installed; the rest of the records belong to systems bought
    during the run.  It is certain when that leaves no choice (none or all
    of the optional systems); otherwise the optional ones are not guessed
    at and certain is False."""

    mandatory = [s.type for s in systems if s.start]

    optional = [s.type for s in systems if not s.start]

    extra = record_count - len(mandatory)

    if extra < 0 or extra > len(optional):
        return set(mandatory), False

    if extra == 0:
        return set(mandatory), True

    if extra == len(optional):
        return set(mandatory) | set(optional), True

    return set(mandatory), False


def build_scene(layout, systems, installed, width, height, margin=12):
    """Drawing primitives for a canvas of width x height pixels.

    Returns (scale, items) where each item is a dict:
      {"kind": "room", "id", "box": (x0, y0, x1, y1), "system": type|None,
       "label": str, "installed": bool}
      {"kind": "door", "line": (x0, y0, x1, y1), "outside": bool}
    Pure arithmetic: the Tk code only has to draw what it is given."""

    xs0 = min(r.x for r in layout.rooms.values())
    ys0 = min(r.y for r in layout.rooms.values())
    xs1 = max(r.x + r.w for r in layout.rooms.values())
    ys1 = max(r.y + r.h for r in layout.rooms.values())

    cols, rows = xs1 - xs0, ys1 - ys0

    scale = max(1.0, min(
        (width - 2 * margin) / cols,
        (height - 2 * margin) / rows,
    ))

    ox = (width - cols * scale) / 2 - xs0 * scale
    oy = (height - rows * scale) / 2 - ys0 * scale

    by_room = {}

    for s in systems:
        by_room.setdefault(s.room, []).append(s)

    items = []

    for room in layout.rooms.values():

        here = by_room.get(room.id, [])

        # A room may hold two systems (medbay + clone bay share a room)
        names = [s.type for s in here]

        shown = [t for t in names if t in installed]

        label_types = shown or names

        items.append({
            "kind": "room",
            "id": room.id,
            "box": (
                ox + room.x * scale,
                oy + room.y * scale,
                ox + (room.x + room.w) * scale,
                oy + (room.y + room.h) * scale,
            ),
            "system": label_types[0] if label_types else None,
            "systems": label_types,
            "label": " + ".join(SYSTEM_NAMES.get(t, t) for t in label_types),
            "installed": bool(shown),
        })

    for door in layout.doors:

        x, y = ox + door.x * scale, oy + door.y * scale

        line = (
            (x, y, x, y + scale) if door.vertical
            else (x, y, x + scale, y)
        )

        items.append({
            "kind": "door",
            "line": line,
            "outside": door.b < 0,
        })

    return scale, items


BLUEPRINT_FILES = (
    "data/blueprints.xml",
    "data/dlcBlueprints.xml",
    "data/dlcBlueprintsOverwrite.xml",   # later files replace earlier ones
)


def load_blueprints(archive):
    """Player ship blueprints from the game's files (see BLUEPRINT_FILES).
    A file that is missing or will not parse is skipped.  {} if none do."""

    merged = {}

    for name in BLUEPRINT_FILES:

        raw = archive.read(name)

        if raw is None:
            continue

        try:
            merged.update(
                parse_blueprints(raw.decode("utf-8", "replace"))
            )
        except ET.ParseError:
            continue

    return merged


def load_ship_layout(archive, blueprints, blueprint_id, gfx_name=""):
    """(Layout, systems, installed, certain) for a save's ship, or None if it
    cannot be built.  Raises LayoutUnavailable, with the reason, for an
    unknown blueprint (a modded ship, say) or a missing or malformed layout
    file.

    installed = the ship's starting systems.  certain is False when the
    ship has optional systems, because what was bought during the run is not
    yet read from the save."""

    entry = blueprints.get(blueprint_id)

    if entry is None:
        raise LayoutUnavailable(
            f"{blueprint_id!r} is not in the game's blueprint files"
        )

    layout_name, systems = entry

    name = f"data/{layout_name or gfx_name}.txt"

    raw = archive.read(name)

    if raw is None:
        raise LayoutUnavailable(f"{name} could not be read from ftl.dat")

    try:
        layout = parse_layout(raw.decode("utf-8", "replace"))
    except ValueError as ex:
        raise LayoutUnavailable(f"{name}: {ex}")

    installed = {s.type for s in systems if s.start}

    certain = all(s.start for s in systems)

    return layout, systems, installed, certain
