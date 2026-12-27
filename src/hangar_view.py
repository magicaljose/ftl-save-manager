"""Hangar-style widgets for the saved ship's systems and loadout."""

import re
import tkinter as tk
from tkinter import font
from tkinter import ttk
import xml.etree.ElementTree as ET

from .hangar_art import EquipmentSprite
from .ship_layout import BLUEPRINT_FILES, SYSTEM_NAMES
from .save_systems import SystemRecord
from .ui_theme import HANGAR_INK, HANGAR_RIM, MINT, SHELL, HangarButton, HoverTooltip


PANEL = "#211b1b"
ICON_WELL = "#79615f"
NAMEPLATE = "#292422"
POWER_WELL = "#302728"
GREEN = "#42ff50"
DIM = "#465e53"
DAMAGE = "#d98364"
BATTERY = "#ffe36a"

SYSTEM_BADGES = {
    "shields": "SH", "engines": "EN", "oxygen": "O₂", "weapons": "WP",
    "drones": "DR", "medbay": "+", "clonebay": "CL", "pilot": "PL",
    "sensors": "SN", "doors": "DO", "teleporter": "TP", "cloaking": "CK",
    "artillery": "AT", "battery": "BT", "mind": "MC", "hacking": "HK",
}
SUBSYSTEMS = {"pilot", "sensors", "doors", "battery"}
# Widths measured from the three columns in the 1280-wide game hangar.
PANEL_WIDTHS = (366, 560, 320)
COMPACT_PANEL_WIDTHS = (318, 460, 262)
PANEL_GAP = 6
GROUP_PAD_X = 6
PANEL_NAMES = {"weapons": "WEAPONS", "drones": "DRONES",
               "augmentations": "AUGMENTATIONS"}


def read_hangar_blueprints(archive):
    """Equipment names, details, sprites and ship-specific slot counts from game data."""
    def elements(path):
        raw = archive.read(path)
        if raw is None:
            return ()
        body = re.sub(r"<\?xml[^>]*\?>", "", raw.decode("utf-8-sig", "replace"))
        try:
            return ET.fromstring(f"<root>{body}</root>").iter()
        except ET.ParseError:
            return ()

    strings = {node.get("name"): node.text for node in elements("data/text_blueprints.xml")
               if node.tag == "text" and node.text}
    names, slots, sprites, equipment = {}, {}, {}, {}
    weapons = _weapon_sprites(elements)
    for path in BLUEPRINT_FILES:
        for node in elements(path):
            key = node.get("name")
            if not key:
                continue
            if node.tag == "shipBlueprint":
                for kind, tag in (("weapons", "weaponSlots"), ("drones", "droneSlots")):
                    value = node.findtext(tag, "").strip()
                    if value.isdecimal() and 0 <= int(value) <= 8:
                        slots.setdefault(key, {})[kind] = int(value)
            elif node.tag in {"weaponBlueprint", "droneBlueprint", "augBlueprint"}:
                equipment[key] = node
                if node.tag == "weaponBlueprint":
                    sprite = weapons.get(node.findtext("weaponArt", "").strip())
                    if sprite:
                        sprites[key] = sprite
                elif node.tag == "droneBlueprint":
                    sprite = _drone_sprite(node, archive)
                    if sprite:
                        sprites[key] = sprite
                for tag in ("short", "title"):
                    label = node.find(tag)
                    if label is not None:
                        name = _blueprint_text(node, tag, strings)
                        if name:
                            names[key] = name
                            break
    details = {key: _equipment_details(node, strings, equipment)
               for key, node in equipment.items()}
    return names, slots, sprites, details


def _blueprint_text(node, tag, strings):
    label = node.find(tag)
    if label is None:
        return ""
    return (label.text or strings.get(label.get("id"), "")).strip()


def _weapon_stats(node):
    stats = []
    for tag, label in (
        ("damage", "Base damage"),
        ("ion", "Ion damage"),
        ("sysDamage", "System damage modifier"),
        ("persDamage", "Crew damage modifier"),
        ("sp", "Shield piercing"),
        ("length", "Beam length"),
        ("chargeLevels", "Max charges"),
        ("missiles", "Missiles per shot"),
        ("stun", "Stun duration"),
    ):
        value = node.findtext(tag, "").strip()
        if value and (tag == "damage" or value != "0"):
            stats.append(f"{label}  {value}" + (" s" if tag == "stun" else ""))
    if node.findtext("type") != "BEAM":
        shots = node.findtext("shots", "").strip()
        projectiles = node.findall("projectiles/projectile")
        if projectiles:
            try:
                shots = str(sum(int(p.get("count", "1")) for p in projectiles
                                if p.get("fake", "false").lower() != "true"))
            except ValueError:
                shots = ""
        if shots:
            stats.insert(0, f"Shots per volley  {shots}")
    if node.findtext("hullBust") == "1":
        stats.append("Double hull damage in systemless rooms")
    if node.findtext("lockdown") == "1":
        stats.append("Locks down rooms")
    return stats


def _equipment_details(node, strings, equipment):
    name = (_blueprint_text(node, "title", strings)
            or _blueprint_text(node, "short", strings) or node.get("name"))
    description = (_blueprint_text(node, "desc", strings)
                   or _blueprint_text(node, "tooltip", strings))
    lines = [name]
    if description:
        lines.extend(("", description))
    stats = []
    for tag, label, unit in (
        ("power", "Power required", ""),
        ("cost", "Store price", " scrap"),
    ):
        value = node.findtext(tag, "").strip()
        if value:
            stats.append(f"{label}  {value}{unit}")
    if node.tag == "weaponBlueprint":
        cooldown = node.findtext("cooldown", "").strip()
        if cooldown:
            stats.append(f"Charge time  {cooldown} s")
        stats.extend(_weapon_stats(node))
    elif node.tag == "droneBlueprint":
        drone_type = node.findtext("type", "").strip()
        if drone_type:
            stats.append(f"Type  {drone_type.replace('_', ' ').title()}")
        if drone_type == "COMBAT":
            weapon = equipment.get(node.findtext("weaponBlueprint", "").strip())
            if weapon is not None:
                stats.extend(_weapon_stats(weapon))
    elif node.tag == "augBlueprint":
        stackable = node.findtext("stackable", "").strip().lower()
        if stackable in {"true", "false"}:
            stats.append("Stackable  " + ("Yes" if stackable == "true" else "No"))
    if stats:
        lines.extend(("", *stats))
    return "\n".join(lines)


def _weapon_sprites(elements):
    sheets, animations, boosts = {}, {}, {}
    for path in ("data/animations.xml", "data/dlcAnimations.xml"):
        for node in elements(path):
            if node.tag == "animSheet" and node.text:
                sheets[node.get("name")] = node
            elif node.tag == "weaponAnim":
                animations[node.get("name")] = node
            elif node.tag == "anim":
                boosts[node.get("name")] = node

    def frame(animation, frame_index=None):
        sheet = sheets.get(animation.findtext("sheet", "").strip())
        start = animation.find("desc")
        if sheet is None or start is None:
            return None
        try:
            width, height = int(sheet.get("fw", "")), int(sheet.get("fh", ""))
            column, row = int(start.get("x", "0")), int(start.get("y", "0"))
            length = int(start.get("length", "1"))
            columns = int(sheet.get("w", "0")) // width
        except (ValueError, ZeroDivisionError):
            return None
        if min(width, height, columns, length) <= 0 or min(column, row) < 0:
            return None
        offset = length - 1 if frame_index is None else min(length - 1, max(0, frame_index))
        index = row * columns + column + offset
        row, column = divmod(index, columns)
        crop = (column * width, row * height, (column + 1) * width, (row + 1) * height)
        return "img/" + sheet.text.strip(), crop

    weapons = {}
    for name, animation in animations.items():
        try:
            charged_frame = int(animation.findtext("chargedFrame", "0"))
        except ValueError:
            charged_frame = 0
        sprite = frame(animation, charged_frame)
        if sprite is None:
            continue
        overlays = []
        glow = animation.findtext("chargeImage", "").strip()
        if glow:
            overlays.append(("img/" + glow, None))
        boost = boosts.get(animation.findtext("boost", "").strip())
        if boost is not None:
            boost_frame = frame(boost)
            if boost_frame:
                overlays.append(boost_frame)
        weapons[name] = EquipmentSprite(*sprite, turn_right=True, overlays=tuple(overlays))
    return weapons


def _drone_sprite(node, archive):
    image = node.findtext("droneImage", "").strip()
    if image:
        for suffix in ("base", "off", "charged"):
            path = f"img/ship/drones/{image}_{suffix}.png"
            if path in archive.entries:
                return EquipmentSprite(path)
    race = node.findtext("type", "").strip().lower()
    if node.get("name") == "BOARDER_ION":
        race = "boarder_ion"
    elif race == "boarder":
        race = "battle"
    path = f"img/people/{race}_base.png"
    if path in archive.entries:
        return EquipmentSprite(path, (0, 0, 35, 35))
    return None


def build_power_strip(parent, loadout, systems, status, art=None):
    strip = ttk.Frame(parent)
    strip.pack(fill="x", padx=10, pady=(0, 6))
    if loadout is None:
        ttk.Label(strip, text="Starting system levels · saved power unavailable").pack()
        records = tuple(SystemRecord(s.type, s.power, s.power) for s in systems if s.start)
    else:
        records = loadout.systems
    if not records:
        return

    row = ttk.Frame(strip)
    row.pack()
    if loadout is not None:
        ttk.Label(row, text=f"REACTOR\n{loadout.reactor}", justify="center",
                  font="TkFixedFont", padding=(6, 0)).pack(side="left")

    capacity = max(record.level for record in records)
    icon_size, icon_bottom = 36, 3
    width, pip_width, pip_height, step = 42, 18, 7, 9
    stack_height = (capacity - 1) * step + pip_height
    height = max(82, icon_bottom + icon_size + 3 + stack_height + 14)
    center = width // 2
    icon_y = height - icon_bottom - icon_size // 2
    pip_bottom = height - icon_bottom - icon_size - 3
    for record in records:
        card = tk.Canvas(row, width=width, height=height, bg=SHELL,
                         highlightthickness=0, borderwidth=0, takefocus=True)
        card.pack(side="left")
        card.create_polygon(
            1, 6, 6, 1, width - 6, 1, width - 1, 6,
            width - 1, height - 6, width - 6, height - 1,
            6, height - 1, 1, height - 6,
            fill=POWER_WELL, outline=HANGAR_RIM, width=2,
        )
        damage = max(0, min(record.damage, record.level))
        usable = record.level - damage
        passive = record.type in SUBSYSTEMS
        for bar in range(record.level):
            bottom = pip_bottom - step * bar
            if bar >= usable:
                color = DAMAGE
            elif passive or bar < record.power:
                color = GREEN
            elif bar < record.power + record.battery_power:
                color = BATTERY
            else:
                color = DIM
            card.create_rectangle(
                center - pip_width // 2, bottom - pip_height, center + pip_width // 2, bottom,
                fill=color, width=0,
            )
        # The center of the source sprite contains the glyph; the outer area is glow.
        icon = art.sprite(
            f"img/icons/s_{record.type}_green2.png", crop=(16, 16, 48, 48), size=icon_size
        ) if art else None
        if icon:
            card.create_image(center, icon_y, image=icon)
            card.image = icon
        else:
            radius = icon_size // 2 - 2
            card.create_oval(center - radius, icon_y - radius, center + radius,
                             icon_y + radius, outline=GREEN)
            card.create_text(center, icon_y, text=SYSTEM_BADGES.get(record.type, "?"),
                             fill=GREEN, font="TkFixedFont")
        name = SYSTEM_NAMES.get(record.type, record.type)
        detail = f"{name} · Level {record.level}"
        if loadout is not None:
            if not passive:
                detail += f" · {record.power} powered"
                if record.battery_power:
                    detail += f" · {record.battery_power} battery"
            detail += f" · {damage} damaged"
        for event in ("<Enter>", "<FocusIn>"):
            card.bind(event, lambda _, text=detail: status.set(text))
        for event in ("<Leave>", "<FocusOut>"):
            card.bind(event, lambda _: status.set("Hover over a room or system."))


def build_loadout_panels(parent, crew, loadout, installed, names, slots,
                         *, art=None, icons=None, equipment_details=None, crew_tooltip=None, compact=False):
    panels = ttk.Frame(parent, style="HangarGroup.TFrame", padding=(GROUP_PAD_X, 5))
    panels.pack(fill="x", padx=4, pady=(0, 6))
    for column in (1, 3):
        panels.columnconfigure(column, minsize=PANEL_GAP)
    panels.rowconfigure((0, 1), weight=1)

    crew_panel = _panel(panels, "CREW", art, row=0, column=0, rowspan=2)
    if not crew:
        _message(crew_panel, "Crew data unavailable" if crew is None else "No crew aboard")
    else:
        columns = 2 if len(crew) <= 4 else 4
        for index, (member, image) in enumerate(crew):
            slot = _slot(crew_panel, member.name, row=index // columns,
                         column=index % columns, image=image,
                         size=(70 if columns == 4 else 100, 68), icon_height=48)
            if crew_tooltip is not None:
                crew_tooltip(slot, member)

    equipment = loadout.equipment if loadout is not None else None
    equipment_details = equipment_details or {}
    for kind, placement in (
        ("weapons", {"row": 0, "column": 2}),
        ("drones", {"row": 1, "column": 2}),
        ("augmentations", {"row": 0, "column": 4, "rowspan": 2}),
    ):
        panel = _panel(panels, PANEL_NAMES[kind], art, **placement)
        if equipment is None:
            _message(panel, "Loadout unavailable")
            continue
        items = equipment[kind]
        if kind != "augmentations" and kind not in installed and not items:
            if kind == "drones":
                _uninstalled_drones(panel, art)
            else:
                _message(panel, "SYSTEM NOT INSTALLED")
            continue
        vertical = kind == "augmentations"
        if vertical:
            _panel_texture(panel, art, (960, 43, 1250, 220))
        count = max(len(items), 3 if vertical else slots.get(kind, 3))
        if not count:
            _message(panel, "No slots")
        for index in range(count):
            item = items[index] if index < len(items) else None
            name = names.get(item, item) if item else ""
            if vertical:
                card = _augment_slot(panel, name, index, 186 if compact else 218, art)
            else:
                sprite = icons.get(item) if icons else None
                image = art.equipment(sprite, (68, 40)) if art and sprite else None
                card = _slot(panel, name, row=index // 4, column=index % 4, size=(100, 68),
                             empty=item is None, image=image, icon_height=48)
            if item:
                HoverTooltip(card, equipment_details.get(item, name), wraplength=340)

    preferred = COMPACT_PANEL_WIDTHS if compact else PANEL_WIDTHS

    def resize_columns(event):
        # Keep the dividers narrow while giving extra space to the three
        # wells in the same proportions as their default hangar widths.
        widths = tuple(max(frame.winfo_reqwidth() for frame in panels.grid_slaves(column=column))
                       for column in (0, 2, 4))
        available = max(sum(widths), event.width - 2 * (PANEL_GAP + GROUP_PAD_X))
        spare = available - sum(widths)
        targets = tuple(max(0, want - need) for want, need in zip(preferred, widths))
        fraction = min(1, spare / max(1, sum(targets)))
        for index, (need, target) in enumerate(zip(widths, targets)):
            panels.columnconfigure(2 * index, minsize=need + int(target * fraction),
                                   weight=preferred[index])

    panels.bind("<Configure>", resize_columns)
    return panels


def _panel(parent, title, art, **placement):
    frame = tk.Frame(parent, bg=HANGAR_RIM)
    frame.grid(sticky="nsew", **placement)
    title_label = section_title(frame, title)
    style_section_title(title_label, art)
    rim = ttk.Frame(frame, style="HangarWell.TFrame", padding=5)
    rim.pack(fill="both", expand=True)
    panel = tk.Frame(rim, bg=PANEL, pady=2)
    panel.pack(fill="both", expand=True)
    return panel


def section_title(parent, title):
    label = tk.Label(parent, text=title, anchor="w", bg=HANGAR_RIM, fg=HANGAR_INK,
                     font="TkFixedFont", padx=5, pady=1)
    label.pack(fill="x")
    return label


def style_section_title(label, art):
    heading = art.heading(label.cget("text"), color=HANGAR_INK) if art else None
    label.configure(image=heading or "")
    label.image = heading


def _message(panel, text):
    tk.Label(panel, text=text, bg=PANEL, fg=MINT, font="TkFixedFont",
             padx=8, pady=9).pack(fill="both", expand=True)


def _panel_texture(panel, art, crop):
    canvas = tk.Canvas(panel, bg=PANEL, height=64, highlightthickness=0, borderwidth=0)
    canvas.place(relwidth=1, relheight=1)
    canvas.tk.call("lower", str(canvas))
    left, top, right, bottom = crop
    texture = art.sprite("img/customizeUI/box_shipequip.png", crop=crop,
                         size=(right - left, bottom - top)) if art else None
    if texture:
        canvas.create_image(0, 0, image=texture, tags="centered")
        canvas.texture = texture

    def center_items(event):
        for item in canvas.find_withtag("centered"):
            canvas.coords(item, event.width // 2, event.height // 2)

    canvas.bind("<Configure>", center_items)
    return canvas


def _uninstalled_drones(panel, art):
    text = "SYSTEM NOT INSTALLED"
    canvas = _panel_texture(panel, art, (393, 151, 932, 220))
    caption = art.heading(text, scale=3) if art else None
    if caption:
        canvas.create_image(0, 0, image=caption, tags="centered")
        canvas.caption = caption
    else:
        canvas.create_text(0, 0, text=text, font="TkFixedFont", fill=MINT, tags="centered")
    panel.configure(height=64)


def _augment_slot(panel, name, row, width, art):
    height = 39
    edge = "#ebf5e5" if name else "#a0ada1"
    fill = ICON_WELL if name else NAMEPLATE
    card = tk.Canvas(panel, width=width, height=height, bg=edge,
                     highlightthickness=0, borderwidth=0)
    card.grid(row=row, column=0, sticky="ew", padx=12, pady=3)
    panel.columnconfigure(0, weight=1)

    def draw(event):
        width = event.width
        if width <= 16:
            return
        card.delete("all")
        card.create_rectangle(4, 4, width - 4, height - 4, fill=fill, width=0)
        if name:
            caption = art.heading(name, hollow=False, scale=2, max_width=width - 16) if art else None
            if caption:
                card.create_image(width // 2, height // 2, image=caption)
                card.caption = caption
            else:
                card.create_text(width // 2, height // 2, text=name,
                                 font="TkFixedFont", fill="#ffffff", width=width - 16)

    card.bind("<Configure>", draw)
    return card


def _slot(panel, text, *, row, column, size, icon_height, image=None, empty=False):
    width, height = size
    card = tk.Canvas(panel, width=width, height=height, bg=PANEL,
                     highlightthickness=0, borderwidth=0)
    card.grid(row=row, column=column, padx=4, pady=3)
    panel.columnconfigure(column, weight=1, uniform="slots")
    border = "#a0ada1" if empty else "#ebf5e5"
    bevel = "#6f8379" if empty else "#b0c3b7"

    def face(top, bottom, fill):
        card.create_polygon(4, top, width - 5, top, width - 1, top + 4,
                            width - 1, bottom - 4, width - 5, bottom, 4, bottom,
                            0, bottom - 4, 0, top + 4, fill=fill, outline=bevel)
        card.create_polygon(4, top + 1, width - 5, top + 1, width - 2, top + 4,
                            width - 2, bottom - 4, width - 5, bottom - 1,
                            4, bottom - 1, 1, bottom - 4, 1, top + 4,
                            fill=fill, outline=border, width=2)

    if icon_height:
        # Leave a two-pixel divider in the same rim that borders the card.
        face(0, height - 1, border)
        card.create_polygon(5, 2, width - 6, 2, width - 2, 5,
                            width - 2, icon_height - 1, 2, icon_height - 1, 2, 5,
                            fill=PANEL if empty else ICON_WELL)
        card.create_polygon(2, icon_height + 1, width - 2, icon_height + 1,
                            width - 2, height - 5, width - 6, height - 2,
                            5, height - 2, 2, height - 5,
                            fill=PANEL if empty else NAMEPLATE)
        if image is not None:
            card.create_image(width // 2, icon_height // 2, image=image)
            card.image = image
    else:
        face(0, height - 1, PANEL if empty else NAMEPLATE)

    if text:
        caption = font.nametofont("TkFixedFont", card)
        display = text
        while caption.measure(display) > width - 10:
            display = display.removesuffix("…")[:-1] + "…"
        card.create_text(width // 2, (icon_height + height) // 2,
                         text=display, fill=MINT, font=caption)
    return card


def show_raw_details(parent, details):
    window = tk.Toplevel(parent)
    window.title("Save Details")
    window.transient(parent)
    ttk.Label(window, text=details, justify="left", font="TkFixedFont",
              padding=16).pack(fill="both", expand=True)
    HangarButton(window, text="Close", command=window.destroy).pack(pady=(0, 10))
    window.bind("<Escape>", lambda _: window.destroy())
