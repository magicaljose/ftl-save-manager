"""layout_window.py - resizable window showing a ship's rooms, doors and the
system in each room.  The geometry comes from ship_layout.build_scene(); this
file only draws it."""

import tkinter as tk
from tkinter import ttk

from .ship_layout import build_scene, SYSTEM_NAMES

try:
    from PIL import ImageTk
    from .ship_art import ShipArt
except ImportError:
    ShipArt = None      # no Pillow: plain rectangle view

BG = "#181a20"
ROOM_ON = "#34425a"
ROOM_OFF = "#24282f"
ROOM_EDGE = "#96a0b4"
ROOM_HOVER = "#7fb0ff"
DOOR = "#f0dc5a"
AIRLOCK = "#e67840"
TEXT_ON = "#ebebeb"
TEXT_OFF = "#6e6e78"


def installed_door_level(records):
    """Door Control level from the save's records: 0 if not installed, and
    1 (the plain style) if the save could not be read."""

    if records is None:
        return 1

    record = records.get("doors")

    return record.level if record else 0


class LayoutWindow(tk.Toplevel):

    def __init__(self, parent, title, layout, systems, installed, certain,
                 archive=None, layout_name="", gfx_name="",
                 records=None):

        super().__init__(parent)

        self.title(title)

        self.geometry("760x520")

        self.minsize(360, 260)

        self.ship_layout = layout
        self.systems = systems
        self.installed = installed
        self.certain = certain

        # {type: SystemRecord} read from the save, or None
        self.records = records

        self.by_room = {}

        for s in systems:
            self.by_room.setdefault(s.room, []).append(s)

        self.redraw_job = None

        # The game-art picture; None means draw plain rectangles.
        self.art = None
        self.photo = None
        self.boxes = {}
        self.hover_room = None

        if ShipArt is not None and archive is not None and layout_name:

            try:

                self.art = ShipArt(
                    archive, layout, systems, installed,
                    layout_name, gfx_name,
                    door_level=installed_door_level(records)
                )

            except Exception as ex:

                print("SHIP ART FAILED:", ex)

        self.canvas = tk.Canvas(
            self,
            background=BG,
            highlightthickness=0
        )

        self.canvas.pack(
            fill="both",
            expand=True
        )

        self.status_var = tk.StringVar(
            value="Hover over a room."
        )

        ttk.Label(
            self,
            textvariable=self.status_var,
            anchor="w"
        ).pack(
            fill="x",
            padx=8,
            pady=(4, 0)
        )

        if records is not None:

            note = "Dim rooms: systems not installed."

        elif not certain:

            note = (
                "The save's systems could not be read.  Bright rooms: "
                "systems the ship starts with.  Dim rooms: systems it "
                "could have bought."
            )

        else:

            note = ""

        if self.art is None:

            note = (note + "  Yellow: doors.  Orange: airlocks.").strip()

        if self.art is not None and self.art.missing:

            note = (
                note + "  Not found in ftl.dat: "
                + ", ".join(self.art.missing)
            ).strip()


        ttk.Label(
            self,
            text=note,
            foreground="gray",
            wraplength=720,
            justify="left"
        ).pack(
            fill="x",
            padx=8,
            pady=(0, 6)
        )

        self.canvas.bind(
            "<Configure>",
            self.schedule_redraw
        )

        if self.art is not None:

            self.canvas.bind("<Motion>", self.on_motion)

            self.canvas.bind("<Leave>", lambda e: self.set_hover(None))

    def schedule_redraw(self, event=None):

        # Resizing fires many events; draw once when they settle.
        if self.redraw_job is not None:
            self.after_cancel(self.redraw_job)

        self.redraw_job = self.after(30, self.redraw)

    def redraw(self):

        self.redraw_job = None

        width = self.canvas.winfo_width()
        height = self.canvas.winfo_height()

        if width < 50 or height < 50:
            return

        if self.art is not None:

            self.draw_art(width, height)

            return

        scale, items = build_scene(
            self.ship_layout,
            self.systems,
            self.installed,
            width,
            height
        )

        self.canvas.delete("all")

        font_size = max(7, min(13, int(scale / 5)))

        for item in items:

            if item["kind"] != "room":
                continue

            x0, y0, x1, y1 = item["box"]

            tag = f"room{item['id']}"

            self.canvas.create_rectangle(
                x0, y0, x1, y1,
                fill=ROOM_ON if item["installed"] else ROOM_OFF,
                outline=ROOM_EDGE,
                width=2,
                tags=(tag,)
            )

            if item["label"]:

                self.canvas.create_text(
                    (x0 + x1) / 2,
                    (y0 + y1) / 2,
                    text=item["label"].replace(" + ", "\n"),
                    fill=TEXT_ON if item["installed"] else TEXT_OFF,
                    font=("Segoe UI", font_size),
                    width=max(10, x1 - x0 - 8),
                    justify="center",
                    tags=(tag,)
                )

            self.canvas.tag_bind(
                tag,
                "<Enter>",
                lambda e, i=item: self.show_room(i)
            )

            self.canvas.tag_bind(
                tag,
                "<Leave>",
                lambda e: self.status_var.set("Hover over a room.")
            )

        for item in items:

            if item["kind"] != "door":
                continue

            self.canvas.create_line(
                *item["line"],
                fill=AIRLOCK if item["outside"] else DOOR,
                width=max(3, int(scale / 10)),
                capstyle="butt"
            )

    def draw_art(self, width, height):

        picture, self.boxes = self.art.fit(width, height)

        # Keep a reference or Tk discards the picture
        self.photo = ImageTk.PhotoImage(picture, master=self)

        self.canvas.delete("all")

        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")

        self.hover_room = None

    def on_motion(self, event):

        found = None

        for rid, (x0, y0, x1, y1) in self.boxes.items():

            if x0 <= event.x < x1 and y0 <= event.y < y1:

                found = rid
                break

        self.set_hover(found)

    def set_hover(self, rid):

        if rid == self.hover_room:
            return

        self.hover_room = rid

        self.canvas.delete("hover")

        if rid is None:

            self.status_var.set("Hover over a room.")

            return

        self.canvas.create_rectangle(
            *self.boxes[rid],
            outline=ROOM_HOVER,
            width=3,
            tags=("hover",)
        )

        self.show_room({"id": rid})

    def show_room(self, item):

        here = self.by_room.get(item["id"], [])

        if not here:

            self.status_var.set(f"Room {item['id']}: no system")

            return

        parts = []

        for s in here:

            if self.records is not None:

                record = self.records.get(s.type)

                name = SYSTEM_NAMES.get(s.type, s.type)

                if record is None:

                    parts.append(f"{name} (not installed)")

                else:

                    damage = (
                        f", {record.damage} damaged"
                        if record.damage else ""
                    )

                    parts.append(f"{name} (level {record.level}{damage})")

                continue

            state = (
                "starting system"
                if s.start
                else "optional - not confirmed"
            )

            parts.append(
                f"{SYSTEM_NAMES.get(s.type, s.type)} "
                f"(level {s.power} at start, {state})"
            )

        self.status_var.set(
            f"Room {item['id']}: " + "; ".join(parts)
        )
