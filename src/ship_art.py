"""ship_art.py - draw a ship's layout using the game's own art.

All art is read from ftl.dat through the archive (archive.read(name) gives
bytes or None); nothing is copied to disk.  The picture is composed once at
the game's native size (35 pixels per tile) and then scaled to the window.

Layers, bottom to top: hull, floor, room tiles, system interiors, walls,
system icons, doors.  Any picture that is missing is simply left out.

No Tk in here so it can be tested on its own.  Needs Pillow.
"""

import io
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw, ImageEnhance

from .ship_layout import TILE, parse_chassis

BACKGROUND = (24, 26, 32, 255)
FLOOR_ON = (230, 226, 219, 255)
FLOOR_OFF = (150, 148, 145, 255)
GRID = (172, 168, 160, 255)
WALL = (0, 0, 0, 255)

# Door sheet: columns are opening frames (0 = closed); rows are styles.
# Row 0 orange (no Door Control, or level 1), 1 grey (level 2),
# 2 striped (level 3).  Row = level - 1, as in ftl-profile-editor.
DOOR_SHEET = "img/effects/door_sheet.png"
MAX_DOOR_LEVEL = 3          # highest installable Door Control level


class ShipArt:
    """The composed picture of one ship.

    image      native-size RGBA picture
    boxes      {room id: (x0, y0, x1, y1)} in that picture's pixels
    missing    names of ship pictures (hull / floor) that could not be loaded
    """

    def __init__(self, archive, layout, systems, installed,
                 layout_name, gfx_name="", door_level=1):
        """door_level is the installed Door Control level (0 = none)."""

        self.archive = archive
        self.missing = []
        self.cache = {}

        gfx = gfx_name or layout_name

        raw = archive.read(f"data/{layout_name}.xml")

        chassis = None

        if raw is not None:
            try:
                chassis = parse_chassis(raw.decode("utf-8-sig", "replace"))
            except (ValueError, ET.ParseError):
                chassis = None

        # Positions are relative to tile (0, 0) of the room grid.
        pictures = []

        if chassis is not None:

            hx, hy = chassis.image_x, chassis.image_y

            for suffix, pos in (
                ("base", (hx, hy)),
                # the floor offset is measured from the hull's corner
                ("floor", (hx + chassis.floor_x, hy + chassis.floor_y)),
            ):
                name = f"img/ship/{gfx}_{suffix}.png"
                picture = self.load(name)

                if picture is None:
                    self.missing.append(name)
                else:
                    pictures.append((suffix, picture, pos))

        rooms = layout.rooms.values()

        extents = [
            (r.x * TILE, r.y * TILE, (r.x + r.w) * TILE, (r.y + r.h) * TILE)
            for r in rooms
        ]

        extents += [
            (x, y, x + p.width, y + p.height) for _, p, (x, y) in pictures
        ]

        # Half a tile spare so airlock doors on the outer edge are not cut off
        pad = TILE // 2

        left = min(e[0] for e in extents) - pad
        top = min(e[1] for e in extents) - pad
        right = max(e[2] for e in extents) + pad
        bottom = max(e[3] for e in extents) + pad

        self.origin = (-left, -top)

        self.image = Image.new("RGBA", (right - left, bottom - top),
                               (0, 0, 0, 0))

        self.hull = None
        for suffix, picture, (x, y) in pictures:
            self.paste(picture, x, y)
            if suffix == "base":
                self.hull = self.image.copy()

        by_room = {}

        for s in systems:
            by_room.setdefault(s.room, []).append(s)

        self.boxes = {}

        draw = ImageDraw.Draw(self.image)

        ox, oy = self.origin

        for room in rooms:

            here = by_room.get(room.id, [])

            owned = [s for s in here if s.type in installed]

            # Medbay and clone bay share a room: draw the installed one,
            # otherwise the first listed.
            system = (owned or here or [None])[0]

            dim = bool(here) and not owned

            x0, y0 = room.x * TILE + ox, room.y * TILE + oy
            x1, y1 = x0 + room.w * TILE, y0 + room.h * TILE

            self.boxes[room.id] = (x0, y0, x1, y1)

            draw.rectangle((x0, y0, x1 - 1, y1 - 1),
                           fill=FLOOR_OFF if dim else FLOOR_ON)

            for gx in range(x0 + TILE, x1, TILE):
                draw.line((gx, y0, gx, y1 - 1), fill=GRID)

            for gy in range(y0 + TILE, y1, TILE):
                draw.line((x0, gy, x1 - 1, gy), fill=GRID)

            if system is not None:
                self.draw_interior(room, system, dim)

            draw.rectangle((x0 - 1, y0 - 1, x1, y1), outline=WALL, width=2)

            if system is not None:
                self.draw_icon(room, system.type, dim)

        self.draw_doors(layout.doors, door_level)

    def load(self, name):

        if name not in self.cache:

            raw = self.archive.read(name)
            picture = None

            if raw is not None:
                try:
                    picture = Image.open(io.BytesIO(raw)).convert("RGBA")
                except (OSError, ValueError):
                    picture = None

            self.cache[name] = picture

        return self.cache[name]

    def paste(self, picture, x, y):
        """Composite picture with its top left at grid pixel (x, y)."""

        layer = Image.new("RGBA", self.image.size, (0, 0, 0, 0))

        layer.paste(picture, (x + self.origin[0], y + self.origin[1]))

        self.image.alpha_composite(layer)

    def draw_interior(self, room, system, dim):

        x, y = room.x * TILE, room.y * TILE
        w, h = room.w * TILE, room.h * TILE

        picture = self.load(
            f"img/ship/interior/{system.image or 'room_' + system.type}.png"
        )

        # An interior made for another room shape is not used
        if picture is not None and picture.size == (w, h):
            self.paste(faded(picture) if dim else picture, x, y)
            return

        if system.type == "teleporter":
            # one pad on every tile
            names = ["teleporter_off"]
            spots = [(x + i * TILE, y + j * TILE)
                     for i in range(room.w) for j in range(room.h)]

        elif system.type == "clonebay":
            names = ["clone_bottom", "clone_top"]
            spots = [(x, y)]

        else:
            return

        for name in names:

            part = self.load(f"img/ship/interior/{name}.png")

            if part is None:
                continue

            for sx, sy in spots:
                self.paste(
                    faded(part) if dim else part,
                    sx + (TILE - part.width) // 2,
                    sy + (TILE - part.height) // 2
                )

    def draw_icon(self, room, kind, dim):

        icon = self.load(f"img/icons/s_{kind}_overlay.png")

        if icon is None:
            return

        if dim:
            icon = faded(icon)

        self.paste(
            icon,
            room.x * TILE + (room.w * TILE - icon.width) // 2,
            room.y * TILE + (room.h * TILE - icon.height) // 2
        )

    def draw_doors(self, doors, level):

        sheet = self.load(DOOR_SHEET)

        if sheet is None:
            return

        row = min(max(level, 1), MAX_DOOR_LEVEL) - 1

        # A sheet with fewer rows (a modded one) falls back to the first
        if (row + 1) * TILE > sheet.height:
            row = 0

        # Closed frame, drawn for a vertical wall
        upright = sheet.crop((0, row * TILE, TILE, (row + 1) * TILE))
        flat = upright.transpose(Image.ROTATE_90)

        half = TILE // 2

        for door in doors:

            x, y = door.x * TILE, door.y * TILE

            if door.vertical:
                self.paste(upright, x - half, y)
            else:
                self.paste(flat, x, y - half)

    def fit(self, width, height, margin=8, *, show_rooms=True):
        """(picture, boxes) scaled to sit centred in width x height.  The
        picture is exactly that size; boxes are in its pixels. With rooms
        hidden, the hull uses the same bounds and there are no room boxes."""

        scale = max(0.05, min(
            (width - 2 * margin) / self.image.width,
            (height - 2 * margin) / self.image.height,
        ))

        size = (max(1, round(self.image.width * scale)),
                max(1, round(self.image.height * scale)))

        source = self.image if show_rooms or self.hull is None else self.hull

        if scale > 1:
            # Enlarge by a whole factor first so pixel art stays crisp
            factor = int(scale) + 1
            source = source.resize(
                (source.width * factor, source.height * factor),
                Image.NEAREST
            )

        scaled = source.resize(size, Image.LANCZOS)

        left = (width - size[0]) // 2
        top = (height - size[1]) // 2

        canvas = Image.new("RGBA", (width, height), BACKGROUND)

        layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        layer.paste(scaled, (left, top))
        canvas.alpha_composite(layer)

        boxes = {
            rid: (left + b[0] * scale, top + b[1] * scale,
                  left + b[2] * scale, top + b[3] * scale)
            for rid, b in self.boxes.items()
            if show_rooms
        }

        return canvas, boxes


def faded(picture):
    """Greyed, half transparent copy, for systems not confirmed installed."""

    alpha = picture.getchannel("A").point(lambda a: a // 2)

    out = ImageEnhance.Color(picture).enhance(0.0)

    out.putalpha(alpha)

    return out
