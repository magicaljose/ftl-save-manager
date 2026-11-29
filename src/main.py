import base64
import io
import math
import sys
from fractions import Fraction
import tkinter as tk
from tkinter import filedialog, ttk
from tkinter import messagebox
from tkinter import simpledialog

from pathlib import Path

from .config import (
    APP_ICON,
    DEFAULT_CONFIG,
    find_config_file,
    load_config,
    save_config,
    IMAGES_DIR
)

from .save_manager import SaveManager

from .ftl_archive import FtlArchive, find_archive
from .game_launcher import find_game_executable, launch_game
from .layout_window import LayoutWindow
from .save_systems import SaveReadError, read_installed_systems
from .ship_layout import (
    LayoutUnavailable,
    load_blueprints,
    load_ship_layout
)

from .settings_dialog import SettingsDialog
from .version import APP_VERSION


APP_NAME = "FTL Save Manager"

# Ship pictures come from ftl.dat, scaled to fit 300x180
SHIP_IMAGE_WIDTH = 300
SHIP_IMAGE_HEIGHT = 180

# Shown when a ship has no picture of its own (or it will not load)
MISSING_SHIP_NAME = "missing_ship_300x180.png"      # in images/
MISSING_CREW_NAME = "missing_crew_70x70.png"      # in images/

# Crew icons come from the game's own sprite sheets: frame 0 of
# img/people/<race>_base.png inside ftl.dat (35x35 pixels, magnified).
# If one cannot be loaded, images/missing_crew_70x70.png is shown instead.
CREW_SPRITE_FRAME = 35
CREW_ICON_ZOOM = 2
CREW_ICON_SIZE = CREW_SPRITE_FRAME * CREW_ICON_ZOOM
CREW_CELL_WIDTH = 88      # pixels one crew cell may use, icon and name
CREW_NAME_WRAP = 80       # names wider than this wrap onto a second line
CREW_MIN_COLS = 2         # never narrower than this, however tight the window


# Save-file race id -> name shown in the grid (a few ids are internal names)
CREW_SPECIES = {
    "human": "Human",
    "engi": "Engi",
    "mantis": "Mantis",
    "rock": "Rock",
    "energy": "Zoltan",
    "slug": "Slug",
    "crystal": "Crystal",
    "anaerobic": "Lanius",
    "ghost": "Ghost",
}


def crew_species(race):
    """Display name for a race id; unknown ids are shown tidied up."""

    return CREW_SPECIES.get(
        race,
        race.replace("_", " ").title()
    )


def ship_fit_ratio(width, height):
    """(zoom, subsample) that shrinks a width x height picture to fit inside
    300x180 (never enlarges).  Tk scales by zoom/subsample, so 3/7 is
    zoom 3, subsample 7."""

    if width <= 0 or height <= 0:
        return 1, 1

    scale = min(
        1.0,
        SHIP_IMAGE_WIDTH / width,
        SHIP_IMAGE_HEIGHT / height
    )

    # Best fraction zoom/sub (sub up to 16) that does not exceed the scale.
    # Fixed-size search: nothing here can loop forever.
    best = Fraction(1, 16)

    for sub in range(1, 17):

        zoom = int(scale * sub)

        if zoom >= 1 and Fraction(zoom, sub) > best:
            best = Fraction(zoom, sub)

    return best.numerator, best.denominator


_PILLOW_WARNED = False


def render_ship_png(raw):
    """Smoothly scaled 300x180-fitting PNG bytes for a ship picture, or
    None if Pillow is not installed or cannot read it.  Transparent margins
    are trimmed first so the ship fills the space."""

    global _PILLOW_WARNED

    try:
        from PIL import Image
    except ImportError:
        if not _PILLOW_WARNED:
            _PILLOW_WARNED = True
            print(
                "PILLOW NOT INSTALLED: ship pictures will look blocky "
                "(pip install pillow)"
            )
        return None

    try:

        picture = Image.open(io.BytesIO(raw)).convert("RGBA")

        box = picture.getchannel("A").getbbox()

        if box:
            picture = picture.crop(box)

        picture.thumbnail(
            (SHIP_IMAGE_WIDTH, SHIP_IMAGE_HEIGHT),
            Image.LANCZOS
        )

        out = io.BytesIO()

        picture.save(out, "PNG")

        return out.getvalue()

    except Exception:

        return None


def crew_grid_shape(count, width):
    """(rows, cols) for `count` crew in `width` pixels.

    Fit as many columns as the width allows, then balance the rows, so
    8 crew make 1x8 when wide, 2x4 when narrower, 3x3 when narrower still
    (never a lopsided 6+2)."""

    if count <= 0:
        return 0, 0

    max_cols = max(CREW_MIN_COLS, width // CREW_CELL_WIDTH)

    rows = math.ceil(count / max_cols)

    cols = math.ceil(count / rows)

    return rows, cols

# (key, heading, width)
TREE_COLUMNS = (
    ("name", "Name", 300),
    ("ship", "Ship", 110),
    ("layout", "Layout", 55),
    ("sector", "Sector", 60),
    ("difficulty", "Difficulty", 75),
    ("folder", "Folder", 110),
    ("date", "Date", 140),
)


class CrewTooltip:
    def __init__(self, widget, member):
        self.widget = widget
        self.pending = None
        self.popup = None
        lines = [f"{member.name} · {crew_species(member.race)}",
                 f"Health  {member.health} HP"]
        if member.skills:
            lines.extend(("", "Skill XP"))
            lines.extend(f"{name}  {value}" for name, value in member.skills.items())
        if member.counters:
            lines.append("")
            lines.extend(f"{name}  {value}" for name, value in member.counters.items())
        self.text = "\n".join(lines)
        widget.bind("<Enter>", self.schedule)
        for event in ("<Leave>", "<ButtonPress>", "<Unmap>", "<Destroy>"):
            widget.bind(event, self.hide)

    def schedule(self, event):
        self.hide()
        self.pending = self.widget.after(400, self.show)

    def show(self):
        self.pending = None
        owner = self.widget.winfo_toplevel()
        popup = self.popup = tk.Toplevel(owner)
        popup.withdraw()
        popup.overrideredirect(True)
        popup.transient(owner)
        ttk.Label(popup, text=self.text, justify="left", padding=(10, 8),
                  relief="solid").pack()
        popup.update_idletasks()
        x, y = self.widget.winfo_pointerxy()
        width, height = popup.winfo_reqwidth(), popup.winfo_reqheight()
        if x + 14 + width > self.widget.winfo_screenwidth():
            x -= width + 28
        if y + 18 + height > self.widget.winfo_screenheight():
            y -= height + 36
        popup.geometry(f"{x + 14:+d}{y + 18:+d}")
        popup.deiconify()

    def hide(self, event=None):
        if self.pending is not None:
            self.widget.after_cancel(self.pending)
            self.pending = None
        if self.popup is not None:
            self.popup.destroy()
            self.popup = None


class FTLSaveManagerApp:

    def __init__(self, root, config=None):

        self.root = root

        self.config = load_config() if config is None else config

        self.save_manager = SaveManager(
            self.config
        )

        self.selected_save_path = None
        self.visible_saves = []

        # Last archive scan.  Typing in the search box filters this list
        # in memory; Refresh and file operations rescan.
        self.all_saves = []

        # path -> PhotoImage.  Holding the references here is what stops
        # Tk from discarding the pictures.
        self.ship_images = {}

        # Crew grid state (see build_details_panel / layout_crew)
        self.crew_icons = {}
        self.crew_cells = []
        self.crew_shape = None

        # How many grid columns/rows the crew frame currently has
        # configured, so the next arrangement can clear them all.
        self.crew_grid_columns = 0
        self.crew_grid_rows = 0

        # The game archive is opened the first time an icon is needed.
        self.crew_archive = None
        self.crew_archive_tried = False
        self.missing_crew_icon = None
        self.missing_ship_image = None
        self.blueprints = None
        self.layout_meta = None

        self.sort_column = None
        self.sort_reverse = False

        self.search_var = tk.StringVar()

        self.folder_filter_var = tk.StringVar(
            value="All"
        )

        self.save_name_var = tk.StringVar(
            value=self.config.get(
                "last_save_name",
                ""
            )
        )

        self.restore_window()

        self.root.title(
            f"{APP_NAME} v{APP_VERSION}"
)

        self.root.protocol(
            "WM_DELETE_WINDOW",
            self.on_close
        )

        self.build_ui()

        self.refresh_tree()

        self.start_monitor()

    # ============================================================
    # Window Persistence
    # ============================================================

    def restore_window(self):

        width = self.config.get(
            "window_width",
            1100
        )

        height = self.config.get(
            "window_height",
            750
        )

        x = self.config.get(
            "window_x",
            100
        )

        y = self.config.get(
            "window_y",
            100
        )

        self.root.geometry(
            f"{width}x{height}+{x}+{y}"
        )

    def save_window_state(self):

        self.root.update_idletasks()

        self.config["window_width"] = (
            self.root.winfo_width()
        )

        self.config["window_height"] = (
            self.root.winfo_height()
        )

        self.config["window_x"] = (
            self.root.winfo_x()
        )

        self.config["window_y"] = (
            self.root.winfo_y()
        )

        save_config(
            self.config
        )

    # ============================================================
    # UI
    # ============================================================

    def build_ui(self):

        self.status_var = tk.StringVar(
            value=f"Ready - v{APP_VERSION}"
        )

        ttk.Label(
            self.root,
            textvariable=self.status_var,
            relief="sunken"
        ).pack(
            fill="x",
            side="bottom"
        )

        self.build_buttons()
        self.build_status_frame()
        self.build_save_frame()
        self.build_filter_frame()
        self.build_details_panel()
        self.build_tree()

    # ============================================================
    # Top Status
    # ============================================================

    def build_status_frame(self):

        frame = ttk.LabelFrame(
            self.root,
            text="Active Save"
        )

        frame.pack(
            fill="x",
            padx=10,
            pady=10
        )

        active_path = (
            self.save_manager.active_save
        )

        ttk.Label(
            frame,
            text=str(active_path)
        ).pack(
            anchor="w",
            padx=10,
            pady=(5, 2)
        )

        self.modified_label = ttk.Label(
            frame,
            text=""
        )

        self.modified_label.pack(
            anchor="w",
            padx=10
        )

        self.monitor_label = ttk.Label(
            frame,
            text=""
        )

        self.monitor_label.pack(
            anchor="w",
            padx=10,
            pady=(0, 5)
        )

        actions = ttk.Frame(frame)
        actions.pack(anchor="e", padx=10, pady=5)
        ttk.Button(actions, text="Launch FTL", command=self.launch_ftl).pack(
            side="left", padx=(0, 5)
        )
        ttk.Button(actions, text="Settings", command=self.open_settings).pack(side="left")

        self.refresh_active_status()

    def launch_ftl(self):
        configured = self.config.get("game_executable_path", "").strip()
        try:
            path = (
                Path(configured).expanduser()
                if configured
                else find_game_executable(find_archive(self.config.get("ftl_dat_path", "")))
            )
            if path is not None:
                launch_game(path)
                return
            detail = "FTL Save Manager couldn't find the game executable near ftl.dat."
        except (OSError, RuntimeError) as error:
            detail = str(error)

        if messagebox.askyesno(
            "Could Not Launch FTL",
            f"{detail}\n\nOpen Settings → Paths to choose the FTL executable?",
            parent=self.root,
        ):
            self.open_settings(show_paths=True)

    # ============================================================
    # Manual Save Section
    # ============================================================

    def build_save_frame(self):

        frame = ttk.LabelFrame(
            self.root,
            text="Manual Save"
        )

        frame.pack(
            fill="x",
            padx=10,
            pady=(0, 10)
        )

        ttk.Label(
            frame,
            text="Save Name"
        ).grid(
            row=0,
            column=0,
            padx=5,
            pady=8,
            sticky="w"
        )

        ttk.Entry(
            frame,
            textvariable=self.save_name_var,
            width=40
        ).grid(
            row=0,
            column=1,
            padx=5,
            pady=8,
            sticky="w"
        )

        ttk.Label(
            frame,
            text="Folder"
        ).grid(
            row=0,
            column=2,
            padx=5,
            pady=8
        )

        self.folder_var = tk.StringVar(
            value=self.save_manager.default_save_folder()
        )

        self.folder_combo = ttk.Combobox(
            frame,
            textvariable=self.folder_var,
            values=self.save_manager.get_folders(),
            width=25
        )

        self.folder_combo.grid(
            row=0,
            column=3,
            padx=5,
            pady=8
        )

        ttk.Button(
            frame,
            text="Quick Save",
            command=self.quick_save
        ).grid(
            row=0,
            column=4,
            padx=5
        )

        ttk.Button(
            frame,
            text="Save As",
            command=self.save_as
        ).grid(
            row=0,
            column=5,
            padx=5
        )

    # ============================================================
    # Search / Filter
    # ============================================================

    def build_filter_frame(self):

        frame = ttk.Frame(
            self.root
        )

        frame.pack(
            fill="x",
            padx=10
        )

        ttk.Label(
            frame,
            text="Show"
        ).pack(
            side="left"
        )

        self.filter_combo = ttk.Combobox(
            frame,
            textvariable=self.folder_filter_var,
            width=20,
            state="readonly"
        )

        self.update_filter_values()

        self.filter_combo.pack(
            side="left",
            padx=5
        )

        self.filter_combo.bind(
            "<<ComboboxSelected>>",
            lambda e: self.refresh_tree(rescan=False)
        )

        ttk.Label(
            frame,
            text="Search"
        ).pack(
            side="left",
            padx=(20, 5)
        )

        search_entry = ttk.Entry(
            frame,
            textvariable=self.search_var,
            width=30
        )

        search_entry.pack(
            side="left"
        )

        search_entry.bind(
            "<KeyRelease>",
            lambda e: self.refresh_tree(rescan=False)
        )

    # ============================================================
    # Save List
    # ============================================================

    def build_tree(self):

        tree_frame = ttk.Frame(
            self.root
        )

        tree_frame.pack(
            fill="both",
            expand=True,
            padx=10,
            pady=10
        )

        columns = tuple(
            key for key, _, _ in TREE_COLUMNS
        )

        self.tree = ttk.Treeview(
            tree_frame,
            columns=columns,
            show="headings"
        )

        for key, title, width in TREE_COLUMNS:

            self.tree.heading(
                key,
                text=title,
                command=lambda k=key: self.sort_by(k)
            )

            self.tree.column(
                key,
                width=width,
                stretch=(key == "name")
            )

        scrollbar = ttk.Scrollbar(
            tree_frame,
            orient="vertical",
            command=self.tree.yview
        )

        self.tree.configure(
            yscrollcommand=scrollbar.set
        )

        self.tree.pack(
            side="left",
            fill="both",
            expand=True
        )

        scrollbar.pack(
            side="right",
            fill="y"
        )

        self.tree.bind(
            "<<TreeviewSelect>>",
            self.on_select
        )

        self.tree.bind(
            "<Double-1>",
            self.double_click_load
        )

    # ============================================================
    # Selected Save Details
    # ============================================================

    def build_details_panel(self):

        frame = ttk.LabelFrame(
            self.root,
            text="Selected Save"
        )

        frame.pack(
            side="bottom",
            fill="x",
            padx=10,
            pady=(0, 10)
        )

        self.details_var = tk.StringVar(
            value="No save selected."
        )

        # Transparent placeholder keeps the panel the same size when
        # there is no picture to show.
        self.blank_ship_image = tk.PhotoImage(
            width=SHIP_IMAGE_WIDTH,
            height=SHIP_IMAGE_HEIGHT
        )

        # Packed first so it claims the right edge; the text gets the rest.
        # The picture has the "Layout" button under it.
        ship_column = ttk.Frame(frame)

        ship_column.pack(
            side="right",
            padx=10,
            pady=10
        )

        self.ship_image_label = ttk.Label(
            ship_column,
            image=self.blank_ship_image
        )

        self.ship_image_label.pack(
            side="top"
        )

        self.layout_button = ttk.Button(
            ship_column,
            text="Ship Layout...",
            state="disabled",
            command=self.open_layout_window
        )

        self.layout_button.pack(
            side="top",
            fill="x",
            pady=(6, 0)
        )

        self.details_label = ttk.Label(
            frame,
            textvariable=self.details_var,
            justify="left",
            anchor="nw",
            font=("Consolas", 10)
        )

        self.details_label.pack(
            side="left",
            fill="y",
            padx=10,
            pady=10
        )

        # Crew grid: between the text and the picture.  It asks for almost
        # no size of its own (propagation is off) so it simply takes
        # whatever width is left; layout_crew() then picks rows x columns
        # to fit and sets its height.
        self.blank_crew_icon = tk.PhotoImage(
            width=CREW_ICON_SIZE,
            height=CREW_ICON_SIZE
        )

        self.crew_frame = ttk.Frame(
            frame,
            width=1,
            height=1
        )

        self.crew_frame.grid_propagate(False)

        self.crew_frame.pack(
            side="left",
            fill="both",
            expand=True,
            padx=10,
            pady=10
        )

        self.crew_frame.bind(
            "<Configure>",
            self.on_crew_frame_configure
        )


    # ============================================================
    # Buttons
    # ============================================================

    def build_buttons(self):

        frame = ttk.Frame(
            self.root
        )

        frame.pack(
            side="bottom",
            fill="x",
            padx=10,
            pady=(0, 10)
        )

        ttk.Button(
            frame,
            text="Load Selected",
            command=self.load_selected
        ).pack(
            side="left",
            padx=5
        )

        ttk.Button(
            frame,
            text="Delete",
            command=self.delete_selected
        ).pack(
            side="left",
            padx=5
        )

        ttk.Button(
            frame,
            text="Move",
            command=self.move_selected
        ).pack(
            side="left",
            padx=5
        )

        ttk.Button(
            frame,
            text="Refresh",
            command=self.refresh_tree
        ).pack(
            side="left",
            padx=5
        )

    # ============================================================
    # Save Operations
    # ============================================================

    def quick_save(self):

        name = self.save_name_var.get().strip()

        if not name:

            messagebox.showwarning(
                "Name Required",
                "Please specify a save name."
            )

            return

        folder = self.folder_var.get()

        try:

            self.save_manager.create_manual_save(
                name,
                folder
            )

            if self.config.get(
                "remember_last_save_name",
                True
            ):
                self.config[
                    "last_save_name"
                ] = name

                save_config(
                    self.config
                )

            self.status_var.set(
                "Save created."
            )

            self.refresh_tree()

        except Exception as ex:

            messagebox.showerror(
                "Save Failed",
                str(ex)
            )

    def save_as(self):

        name = simpledialog.askstring(
            "Save As",
            "Save Name:"
        )

        if not name:
            return

        self.save_name_var.set(
            name
        )

        self.quick_save()

    # ============================================================
    # Selection Helpers
    # ============================================================

    def on_select(self, event=None):

        selection = self.tree.selection()

        if not selection:

            self.selected_save_path = None

            self.details_var.set(
                "No save selected."
            )

            self.clear_ship_image()

            self.show_crew(None)

            self.set_layout_meta(None)

            return

        item = self.tree.item(
            selection[0]
        )

        self.selected_save_path = Path(
            item["tags"][0]
        )

        self.update_details_panel()

    def update_details_panel(self):

        if not self.selected_save_path:

            self.details_var.set(
                "No save selected."
            )

            self.clear_ship_image()

            self.show_crew(None)

            self.set_layout_meta(None)

            return

        selected = None

        for save in self.visible_saves:

            if save["path"] == self.selected_save_path:

                selected = save
                break

        if selected is None:

            self.details_var.set(
                "Save not found."
            )

            self.clear_ship_image()

            self.show_crew(None)

            self.set_layout_meta(None)

            return

        meta = selected.get("meta")

        if not meta:

            self.details_var.set(
                f"File Size: {selected['size_kb']} KB"
            )

            self.show_ship_image()

            self.show_crew(None)

            self.set_layout_meta(None)

            return

        self.details_var.set(
            f"Ship:         {meta.ship_class} ({meta.layout})\n"
            f"Ship Name:    {meta.ship_name}\n"
            f"Sector:       {meta.sector}\n"
            f"Difficulty:   {meta.difficulty}\n\n"
            f"Hull:         {meta.hull if meta.hull is not None else '?'}\n"
            f"Scrap:        {meta.scrap if meta.scrap is not None else '?'}\n"
            f"Fuel:         {meta.fuel if meta.fuel is not None else '?'}\n"
            f"Missiles:     {meta.missiles if meta.missiles is not None else '?'}\n"
            f"Drone Parts:  {meta.drone_parts if meta.drone_parts is not None else '?'}\n\n"
            f"File Size:    {selected['size_kb']} KB\n"
            f"Folder:       {selected['folder']}"
        )

        self.show_ship_image(
            getattr(meta, "gfx_name", "")
        )

        self.show_crew(meta.crew)

        self.set_layout_meta(meta)

    # ============================================================
    # Crew Grid
    # ============================================================

    def get_crew_archive(self):

        if not self.crew_archive_tried:

            self.crew_archive_tried = True

            path = find_archive(
                self.config.get(
                    "ftl_dat_path",
                    ""
                )
            )

            if path is None:

                print(
                    "FTL DATA FILE NOT FOUND "
                    "(set it in Settings > Paths)"
                )

            else:

                try:

                    self.crew_archive = FtlArchive(path)

                    print("CREW ICONS FROM:", path)

                except (OSError, ValueError) as ex:

                    print("FTL DATA FILE UNREADABLE:", path, "-", ex)

        return self.crew_archive

    def load_icon_from_archive(self, race):

        archive = self.get_crew_archive()

        if archive is None:
            return None

        raw = archive.read(
            f"img/people/{race}_base.png"
        )

        if raw is None:
            return None

        try:

            sheet = tk.PhotoImage(
                data=base64.b64encode(raw).decode("ascii")
            )

            # Copy just the first frame, magnified, into a new image.
            icon = tk.PhotoImage()

            icon.tk.call(
                icon.name,
                "copy",
                sheet.name,
                "-from",
                0,
                0,
                CREW_SPRITE_FRAME,
                CREW_SPRITE_FRAME,
                "-zoom",
                CREW_ICON_ZOOM,
                CREW_ICON_ZOOM
            )

            return icon

        except tk.TclError as ex:

            print("CREW ICON FAILED:", race, "-", ex)

            return None

    def load_ship_from_archive(self, gfx_name):
        """The ship's own picture from ftl.dat (img/ship/<gfx>_base.png),
        scaled to fit 300x180.  None if it is not available."""

        if not gfx_name:
            return None

        key = ("ftl", gfx_name)

        if key in self.ship_images:
            return self.ship_images[key]

        photo = None

        archive = self.get_crew_archive()

        raw = (
            archive.read(f"img/ship/{gfx_name}_base.png")
            if archive is not None
            else None
        )

        if raw is not None:

            try:

                smooth = render_ship_png(raw)

                if smooth is not None:

                    photo = tk.PhotoImage(
                        data=base64.b64encode(smooth).decode("ascii")
                    )

                else:

                    # No Pillow: Tk's own (blocky) scaling
                    full = tk.PhotoImage(
                        data=base64.b64encode(raw).decode("ascii")
                    )

                    zoom, sub = ship_fit_ratio(
                        full.width(),
                        full.height()
                    )

                    if (zoom, sub) == (1, 1):

                        photo = full

                    else:

                        photo = tk.PhotoImage()

                        photo.tk.call(
                            photo.name,
                            "copy",
                            full.name,
                            "-zoom",
                            zoom,
                            zoom,
                            "-subsample",
                            sub,
                            sub
                        )

            except tk.TclError as ex:

                print("SHIP IMAGE FAILED:", gfx_name, "-", ex)

                photo = None

        # Misses are remembered too, so the archive is tried once per ship
        self.ship_images[key] = photo

        return photo

    # ============================================================
    # Ship Layout window
    # ============================================================

    def set_layout_meta(self, meta):

        # Remember which save the button refers to; it needs a blueprint id.
        self.layout_meta = meta

        button = getattr(self, "layout_button", None)

        if button is not None:

            button.configure(
                state=(
                    "normal"
                    if meta is not None and meta.blueprint_id
                    else "disabled"
                )
            )

    def open_layout_window(self):

        meta = getattr(self, "layout_meta", None)

        if meta is None:
            return

        archive = self.get_crew_archive()

        if archive is None:

            messagebox.showinfo(
                "Ship Layout",
                "The FTL game data file (ftl.dat) was not found.\n"
                "Set it in Settings > Paths."
            )

            return

        if self.blueprints is None:

            self.blueprints = load_blueprints(archive)

        try:

            result = load_ship_layout(
                archive,
                self.blueprints,
                meta.blueprint_id,
                getattr(meta, "gfx_name", "")
            )

        except LayoutUnavailable as ex:

            print("SHIP LAYOUT UNAVAILABLE:", ex)

            messagebox.showinfo(
                "Ship Layout",
                f"No layout is available for this ship.\n\n{ex}"
            )

            return

        layout, systems, installed, certain = result

        # What is really installed comes from the save itself.  If it
        # cannot be read, keep the starting systems from the blueprint.
        records = None

        try:

            records = read_installed_systems(
                self.selected_save_path,
                meta.blueprint_id,
                systems
            )

            installed = set(records)

            certain = True

        except SaveReadError as ex:

            print("SAVE SYSTEMS UNREADABLE:", ex)


        LayoutWindow(
            self.root,
            f"{meta.ship_name or meta.ship_class} - layout",
            layout,
            systems,
            installed,
            certain,
            archive=archive,
            layout_name=self.blueprints[meta.blueprint_id][0],
            gfx_name=getattr(meta, "gfx_name", ""),
            records=records
        )

    def get_missing_crew_icon(self):

        # The "?" picture (images/missing_crew_70x70.png); blank space if
        # that file is missing too.
        if self.missing_crew_icon is None:

            try:

                self.missing_crew_icon = tk.PhotoImage(
                    file=str(IMAGES_DIR / MISSING_CREW_NAME)
                )

            except (tk.TclError, OSError):

                print("MISSING CREW IMAGE NOT FOUND:", IMAGES_DIR / MISSING_CREW_NAME)

                self.missing_crew_icon = self.blank_crew_icon

        return self.missing_crew_icon

    def get_crew_icon(self, race):

        if race in self.crew_icons:

            return self.crew_icons[race] or self.get_missing_crew_icon()

        photo = self.load_icon_from_archive(race)

        if photo is None:

            print("NO CREW ICON FOR:", race)

        # Remember misses too (as None) so each race is tried once.
        # Keeping the reference also stops Tk discarding the picture.
        self.crew_icons[race] = photo

        return photo or self.get_missing_crew_icon()

    def show_crew(self, crew):

        for cell in self.crew_cells:

            cell.destroy()

        self.crew_cells = []

        self.crew_shape = None

        if not crew:

            self.crew_frame.configure(
                height=1
            )

            return

        for member in crew:

            cell = ttk.Label(
                self.crew_frame,
                text=(
                    f"{member.name}\n"
                    f"[{crew_species(member.race)}]"
                ),
                image=self.get_crew_icon(member.race),
                compound="top",
                justify="center",
                anchor="center",
                wraplength=CREW_NAME_WRAP
            )
            CrewTooltip(cell, member)
            self.crew_cells.append(cell)

        self.layout_crew()

    def on_crew_frame_configure(self, event):

        self.layout_crew(event.width)

    def layout_crew(self, width=None):

        cells = self.crew_cells

        if not cells:
            return

        if width is None:
            width = self.crew_frame.winfo_width()

        rows, cols = crew_grid_shape(
            len(cells),
            width
        )

        # Setting the height below fires another <Configure>; with the
        # shape unchanged this returns here, so there is no loop.
        if (rows, cols) == self.crew_shape:
            return

        self.crew_shape = (rows, cols)

        # Centering.  The frame is usually bigger than the block of cells,
        # so the block is wrapped in spacer rows/columns (the first and
        # last index) that share all the spare room.  Each cell spans two
        # half-width columns, which lets a short last row (3+3+2, say) sit
        # centred under the full rows.
        count = len(cells)

        last_row_count = count - (rows - 1) * cols

        for index, cell in enumerate(cells):

            row, col = divmod(index, cols)

            # Offset in half cells
            offset = (
                cols - last_row_count
                if row == rows - 1
                else 0
            )

            cell.grid(
                row=1 + row,
                column=1 + offset + 2 * col,
                columnspan=2,
                padx=2,
                pady=2,
                sticky="n"
            )

        half = CREW_CELL_WIDTH // 2

        spacer_column = 2 * cols + 1

        # Clear everything the previous arrangement configured.  It may
        # have been wider or taller (a ship with more crew viewed before
        # this one); leftover spacer weights and minimum widths would
        # push this block off-centre.
        for column in range(self.crew_grid_columns):

            self.crew_frame.grid_columnconfigure(
                column,
                weight=0,
                minsize=0
            )

        for row in range(self.crew_grid_rows):

            self.crew_frame.grid_rowconfigure(
                row,
                weight=0,
                minsize=0
            )

        self.crew_grid_columns = spacer_column + 1
        self.crew_grid_rows = rows + 2

        for column in range(self.crew_grid_columns):

            self.crew_frame.grid_columnconfigure(
                column,
                weight=1 if column in (0, spacer_column) else 0,
                minsize=(
                    half
                    if 0 < column < spacer_column
                    else 0
                )
            )

        for row in range(self.crew_grid_rows):

            self.crew_frame.grid_rowconfigure(
                row,
                weight=1 if row in (0, rows + 1) else 0,
                minsize=0
            )

        self.crew_frame.update_idletasks()

        row_height = max(
            cell.winfo_reqheight() for cell in cells
        ) + 4

        self.crew_frame.configure(
            height=rows * row_height
        )

    # ============================================================
    # Image Helpers
    # ============================================================

    def clear_ship_image(self):

        if not hasattr(self, "ship_image_label"):
            return

        self.ship_image_label.configure(
            image=self.blank_ship_image
        )

    def load_missing_ship_image(self):

        if self.missing_ship_image is None:

            try:

                self.missing_ship_image = tk.PhotoImage(
                    file=str(IMAGES_DIR / MISSING_SHIP_NAME)
                )

            except (tk.TclError, OSError) as ex:

                print("MISSING SHIP IMAGE NOT FOUND:", IMAGES_DIR / MISSING_SHIP_NAME, "-", ex)

        return self.missing_ship_image

    def show_ship_image(self, gfx_name=""):

        # The game's own picture from ftl.dat, else the "missing" picture
        # (images/missing_ship_300x180.png), else blank.  gfx_name "" = nothing
        # to look up.
        photo = (
            self.load_ship_from_archive(gfx_name)
            or self.load_missing_ship_image()
        )

        if photo is None:

            self.clear_ship_image()

            return

        self.ship_image_label.configure(
            image=photo
        )

    # ============================================================
    # Tree Population
    # ============================================================

    def update_filter_values(self):

        values = [
            "All"
        ] + self.save_manager.get_folders()

        self.filter_combo["values"] = values

    def refresh_tree(self, rescan=True):

        self.update_filter_values()

        self.folder_combo["values"] = (
            self.save_manager.get_folders()
        )

        self.selected_save_path = None

        if hasattr(self, "details_var"):

            self.details_var.set(
                "No save selected."
            )

            self.clear_ship_image()

            self.show_crew(None)

            self.set_layout_meta(None)

        for item in self.tree.get_children():

            self.tree.delete(item)

        search_text = (
            self.search_var.get()
        )

        if rescan:

            self.all_saves = self.save_manager.scan_saves()

        # Copy: the sort below works in place and must not reorder
        # the cached scan.
        saves = list(
            self.save_manager.search_saves(
                search_text,
                self.all_saves
            )
        )

        selected_folder = (
            self.folder_filter_var.get()
        )

        if selected_folder != "All":

            saves = [
                s for s in saves
                if s["folder"] == selected_folder
            ]

        self.visible_saves = saves

        if self.sort_column:

            saves.sort(
                key=lambda s: self.sort_key(
                    s,
                    self.sort_column
                ),
                reverse=self.sort_reverse
            )

        for save in saves:

            meta = save.get("meta")

            self.tree.insert(
                "",
                "end",
                values=(
                    save["name"],
                    (
                        meta.ship_class.replace(
                            " Cruiser",
                            ""
                        )
                        if meta else "?"
                    ),
                    meta.layout if meta else "?",
                    meta.sector if meta else "?",
                    meta.difficulty if meta else "?",
                    save["folder"],
                    save["modified"].strftime(
                        "%Y-%m-%d %H:%M:%S"
                    )
                ),
                tags=(
                    str(save["path"]),
                )
            )

        self.update_sort_headings()

        self.refresh_active_status()

    # ============================================================
    # Sorting
    # ============================================================

    def sort_key(self, save, column):

        meta = save.get("meta")

        if column == "name":
            return save["name"].lower()

        if column == "folder":
            return save["folder"].lower()

        if column == "date":
            return save["modified"]

        if column == "sector":
            return meta.sector if meta else -1

        if column == "ship":
            return meta.ship_class.lower() if meta else ""

        if column == "layout":
            return meta.layout if meta else ""

        if column == "difficulty":
            order = {
                "Easy": 0,
                "Normal": 1,
                "Hard": 2
            }

            return order.get(
                meta.difficulty,
                -1
            ) if meta else -1

        return ""

    def sort_by(self, column):

        if self.sort_column == column:

            self.sort_reverse = (
                not self.sort_reverse
            )

        else:

            self.sort_column = column

            #
            # Newest / biggest first feels right for these.
            #
            self.sort_reverse = column in (
                "date",
                "sector"
            )

        self.refresh_tree()

    def update_sort_headings(self):

        for key, title, _ in TREE_COLUMNS:

            if key == self.sort_column:

                arrow = (
                    " ▼"
                    if self.sort_reverse
                    else " ▲"
                )

            else:

                arrow = ""

            self.tree.heading(
                key,
                text=title + arrow
            )

    # ============================================================
    # Load/Delete/Move
    # ============================================================

    def load_selected(self):

        if not self.selected_save_path:
            return

        answer = messagebox.askyesno(
            "Load Save",
            (
                f"Load:\n\n"
                f"{self.selected_save_path.name}\n\n"
                f"The current continue.sav "
                f"will be backed up first."
            )
        )

        if not answer:
            return

        try:

            self.save_manager.load_save(
                self.selected_save_path
            )

            self.status_var.set(
                "Save loaded."
            )

        except Exception as ex:

            messagebox.showerror(
                "Load Failed",
                str(ex)
            )

    def double_click_load(self, event):

        self.load_selected()

    def delete_selected(self):

        if not self.selected_save_path:
            return

        answer = messagebox.askyesno(
            "Delete Save",
            f"Delete {self.selected_save_path.name}?"
        )

        if not answer:
            return

        try:

            self.save_manager.delete_save(
                self.selected_save_path
            )

            self.selected_save_path = None

            self.refresh_tree()

            self.status_var.set(
                "Save deleted."
            )

        except Exception as ex:

            messagebox.showerror(
                "Delete Failed",
                str(ex)
            )

    def move_selected(self):

        if not self.selected_save_path:

            messagebox.showinfo(
                "No Save Selected",
                "Select a save first."
            )

            return

        dialog = tk.Toplevel(self.root)

        dialog.title("Move Save")
        dialog.geometry("420x240")
        dialog.resizable(False, False)

        dialog.transient(self.root)
        dialog.grab_set()

        ttk.Label(
            dialog,
            text="Select destination folder:",
            font=("Segoe UI", 10, "bold")
        ).pack(
            anchor="w",
            padx=15,
            pady=(15, 5)
        )

        folders = self.save_manager.get_folders()

        folder_var = tk.StringVar()

        combo = ttk.Combobox(
            dialog,
            textvariable=folder_var,
            values=folders,
            state="readonly",
            width=40
        )

        combo.pack(
            padx=15,
            fill="x"
        )

        if folders:
            combo.current(0)

        ttk.Separator(
            dialog,
            orient="horizontal"
        ).pack(
            fill="x",
            padx=15,
            pady=15
        )

        ttk.Label(
            dialog,
            text="Or create a new folder:",
            font=("Segoe UI", 10, "bold")
        ).pack(
            anchor="w",
            padx=15,
            pady=(0, 5)
        )

        new_folder_var = tk.StringVar()

        ttk.Entry(
            dialog,
            textvariable=new_folder_var
        ).pack(
            padx=15,
            fill="x"
        )

        button_frame = ttk.Frame(dialog)

        button_frame.pack(
            side="bottom",
            fill="x",
            padx=10,
            pady=10
        )

        def perform_move():

            new_folder = (
                new_folder_var.get()
                .strip()
            )

            selected_folder = (
                folder_var.get()
                .strip()
            )

            target_folder = (
                new_folder
                if new_folder
                else selected_folder
            )

            if not target_folder:

                messagebox.showwarning(
                    "Folder Required",
                    "Please select a folder or create one."
                )

                return

            try:

                self.save_manager.create_folder(
                    target_folder
                )

                self.save_manager.move_save(
                    self.selected_save_path,
                    target_folder
                )

                dialog.destroy()

                self.refresh_tree()

                self.status_var.set(
                    f"Moved to {target_folder}"
                )

            except Exception as ex:

                messagebox.showerror(
                    "Move Failed",
                    str(ex)
                )

        ttk.Button(
            button_frame,
            text="Move",
            command=perform_move
        ).pack(
            side="right",
            padx=5
        )

        ttk.Button(
            button_frame,
            text="Cancel",
            command=dialog.destroy
        ).pack(
            side="right"
        )

        dialog.wait_window()

    # ============================================================
    # Monitoring
    # ============================================================

    def start_monitor(self):

        self.monitor_loop()

    def monitor_loop(self):

        try:

            if (
                self.save_manager.should_autosave()
            ):

                created = (
                    self.save_manager.create_autosave()
                )

                self.refresh_tree()

                self.status_var.set(
                    f"Autosave created: {created.name}"
                )

        except Exception:
            pass

        interval = (
            self.config.get(
                "check_interval_seconds",
                DEFAULT_CONFIG["check_interval_seconds"]
            ) * 1000
        )

        self.root.after(
            interval,
            self.monitor_loop
        )

    # ============================================================
    # Status
    # ============================================================

    def refresh_active_status(self):

        mod_time = (
            self.save_manager
            .get_active_save_modified()
        )

        self.modified_label.configure(
            text=f"Last Updated: {mod_time}"
        )

        status = (
            self.save_manager.get_status()
        )

        if not status["save_exists"]:

            state = "● continue.sav Missing"

        elif not status["autosaves_enabled"]:

            state = "● Monitoring Disabled"

        else:

            state = "● Monitoring"

        autosaves = (
            self.config.get(
                "max_autosaves",
                DEFAULT_CONFIG["max_autosaves"]
            )
        )

        self.monitor_label.configure(
            text=(
                f"{state} | "
                f"Autosaves Enabled: "
                f"{status['autosaves_enabled']} "
                f"({autosaves} retained)"
            )
        )

    # ============================================================
    # Settings
    # ============================================================

    def prompt_for_ftl_data(self):
        if find_archive(self.config.get("ftl_dat_path", "")) is not None:
            return

        if messagebox.askyesno(
            "FTL Game Data",
            "FTL Save Manager couldn't find ftl.dat. You can still save "
            "and restore runs. Ship artwork, crew portraits, and ship "
            "layouts need the game data file.\n\n"
            "Open Settings → Paths to locate it?",
            parent=self.root,
        ):
            self.open_settings(show_paths=True)

    def open_settings(self, *, show_paths=False):

        dialog = SettingsDialog(
            self.root,
            self.config,
            save_folders=self.save_manager.get_folders(),
            show_paths=show_paths,
        )

        self.root.wait_window(
            dialog
        )

        self.config = load_config()

        self.crew_archive = None
        self.crew_archive_tried = False
        self.crew_icons.clear()
        self.blueprints = None
        for key in [k for k in self.ship_images if isinstance(k, tuple)]:

            del self.ship_images[key]

        self.save_manager = SaveManager(
            self.config
        )

        self.folder_var.set(
            self.save_manager.default_save_folder()
        )

        self.refresh_tree()

    # ============================================================
    # Shutdown
    # ============================================================

    def on_close(self):

        self.save_window_state()

        save_config(
            self.config
        )

        self.save_manager.flush_cache()

        self.root.destroy()


def choose_first_run_config(root):
    archive_root = DEFAULT_CONFIG["archive_root"]
    use_default = messagebox.askyesnocancel(
        "Choose Save Archive Location",
        f"Use the default save archive folder?\n\n{archive_root}\n\n"
        "Choose Yes to use this folder, No to pick another folder, "
        "or Cancel to exit.",
        parent=root,
    )
    if use_default is None:
        return None
    if not use_default:
        archive_root = filedialog.askdirectory(
            title="Choose Save Archive Location",
            initialdir=Path.home(),
            mustexist=True,
            parent=root,
        )
        if not archive_root:
            return None
    return dict(DEFAULT_CONFIG, archive_root=archive_root)


def main():
    root = tk.Tk()
    if sys.platform == "win32" and APP_ICON.is_file():
        root.iconbitmap(default=str(APP_ICON))

    if find_config_file() is None:
        root.withdraw()
        setup_label = None
        if sys.platform == "darwin":
            # Aqua's native dialogs need a visible owner on the current desktop.
            root.title(APP_NAME)
            setup_label = ttk.Label(root, text="Choose a save archive folder.", padding=24)
            setup_label.pack(fill="both", expand=True)
            root.update_idletasks()
            width, height = root.winfo_reqwidth(), root.winfo_reqheight()
            x = (root.winfo_screenwidth() - width) // 2
            y = (root.winfo_screenheight() - height) // 2
            root.geometry(f"{width}x{height}+{x}+{y}")
            root.deiconify()
            if not root.winfo_viewable():
                root.wait_visibility()

        config = choose_first_run_config(root)
        if config is None:
            root.destroy()
            return
        if setup_label is not None:
            setup_label.destroy()
        try:
            app = FTLSaveManagerApp(root, config)
            save_config(config)
        except OSError as error:
            messagebox.showerror("Could Not Set Up Save Archive", str(error), parent=root)
            root.destroy()
            return
        root.deiconify()
    else:
        app = FTLSaveManagerApp(root)

    # Let the window manager map the main window before opening a modal dialog.
    if not root.winfo_viewable():
        root.wait_visibility()
    root.after_idle(app.prompt_for_ftl_data)
    root.mainloop()
