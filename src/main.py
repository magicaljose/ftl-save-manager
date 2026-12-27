import base64
import sys
import tkinter as tk
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from tkinter import filedialog, font, ttk
from tkinter import messagebox

from pathlib import Path

from .config import (
    APP_ICON,
    DEFAULT_CONFIG,
    find_config_file,
    load_config,
    save_config,
    IMAGES_DIR
)

from .save_manager import SaveManager, backup_profile
from .save_metadata import parse_file

from .ftl_archive import FtlArchive, find_archive
from .game_launcher import find_game_executable, launch_game
from .layout_window import LayoutWindow
from .save_systems import SaveReadError, read_ship_loadout
from .hangar_art import HangarArt
from .hangar_view import (
    build_loadout_panels,
    read_hangar_blueprints,
    section_title,
    show_raw_details,
    style_section_title,
)
from .ship_layout import (
    LayoutUnavailable,
    load_blueprints,
    load_ship_layout
)

from .settings_dialog import SettingsDialog
from .version import APP_VERSION
from .ui_theme import HangarButton, apply_theme


APP_NAME = "FTL Save Manager"
MISSING_CREW_NAME = "missing_crew_70x70.png"

# Crew icons come from the game's own sprite sheets: frame 0 of
# img/people/<race>_base.png inside ftl.dat (35x35 pixels, magnified).
# If one cannot be loaded, images/missing_crew_70x70.png is shown instead.
CREW_SPRITE_FRAME = 35
CREW_ICON_ZOOM = 2
CREW_ICON_SIZE = CREW_SPRITE_FRAME * CREW_ICON_ZOOM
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


# (key, heading, width)
TREE_COLUMNS = (
    ("name", "NAME", 300),
    ("ship", "SHIP", 110),
    ("layout", "LAYOUT", 62),
    ("sector", "SECTOR", 60),
    ("difficulty", "DIFFICULTY", 90),
    ("folder", "FOLDER", 110),
    ("date", "DATE", 140),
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
        widget.bind("<Leave>", self.leave)
        for event in ("<ButtonPress>", "<Unmap>", "<Destroy>"):
            widget.bind(event, self.hide)

    def leave(self, event):
        # Moving between a card's portrait and caption stays inside the card.
        left, top = self.widget.winfo_rootx(), self.widget.winfo_rooty()
        if (left <= event.x_root < left + self.widget.winfo_width()
                and top <= event.y_root < top + self.widget.winfo_height()):
            return
        self.hide()

    def schedule(self, event):
        self.hide()
        self.pending = self.widget.after(400, self.show)

    def show(self):
        self.pending = None
        owner = self.widget.winfo_toplevel()
        # Keep the tooltip in the owning window so showing it cannot steal
        # activation from Ship Layout or trigger a synthetic Leave event.
        popup = self.popup = ttk.Label(owner, text=self.text, justify="left",
                                      padding=(10, 8), relief="solid", borderwidth=1)
        width, height = popup.winfo_reqwidth(), popup.winfo_reqheight()
        left = self.widget.winfo_rootx() - owner.winfo_rootx()
        top = self.widget.winfo_rooty() - owner.winfo_rooty()
        right = left + self.widget.winfo_width()
        bottom = top + self.widget.winfo_height()
        max_x = max(0, owner.winfo_width() - width)
        max_y = max(0, owner.winfo_height() - height)
        x = min(left, max_x)
        y = min(top, max_y)
        gap = 6
        if top - gap >= height:
            y = top - gap - height
        elif bottom + gap <= max_y:
            y = bottom + gap
        elif right + gap <= max_x:
            x = right + gap
        else:
            x = max(0, left - gap - width)
        popup.place(x=x, y=y)
        popup.lift()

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
        self.traditional_ui = self.config.get("ui_mode") == "Traditional"
        if not self.traditional_ui:
            apply_theme(root)

        self.save_manager = SaveManager(
            self.config
        )

        self.selected_save_path = None
        self.visible_saves = []
        self.save_hover_row = ""
        self.save_hover_job = None
        self.save_hover_card = None

        # Last archive scan.  Typing in the search box filters this list
        # in memory; Refresh and file operations rescan.
        self.all_saves = []
        self.save_folders = ["."]
        self.archive_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="save-library")
        self.archive_scan = None
        self.archive_scan_pending = False
        self.archive_poll = None

        # The game archive is opened the first time an icon is needed.
        self.crew_icons = {}
        self.crew_archive = None
        self.crew_archive_tried = False
        self.missing_crew_icon = None
        self.blueprints = None
        self.hangar_blueprints = None
        self.hangar_art = None
        self.layout_meta = None
        self.selected_layout = None
        self.layout_error = None
        self.selected_panels = None

        self.sort_column = None
        self.sort_reverse = False

        self.search_var = tk.StringVar()

        self.folder_filter_var = tk.StringVar(
            value="All"
        )

        self.save_name_var = tk.StringVar()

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

        self.section_titles = []
        self.status_var = tk.StringVar(
            value=f"Ready - v{APP_VERSION}"
        )

        ttk.Label(
            self.root,
            textvariable=self.status_var,
            style="Status.TLabel"
        ).pack(
            fill="x",
            side="bottom"
        )

        self.build_buttons()
        self.build_toolbar()
        self.build_status_frame()
        self.build_save_frame()
        self.build_details_panel()
        self.refresh_section_headings()
        self.build_tree()

    # ============================================================
    # Top Status
    # ============================================================

    def main_section(self, title=None, **pack):
        if self.traditional_ui:
            section = ttk.LabelFrame(self.root, text=title, padding=6) if title else ttk.Frame(self.root, padding=4)
            section.pack(padx=10, **pack)
            return section
        outer = ttk.Frame(self.root, style="HangarGroup.TFrame", padding=(5, 4))
        outer.pack(padx=10, **pack)
        if title:
            self.section_titles.append(section_title(outer, title))
        body = ttk.Frame(outer, style="HangarWell.TFrame", padding=(6, 4))
        body.pack(fill="both", expand=True)
        return body

    def build_toolbar(self):
        toolbar = self.main_section(fill="x", pady=(6, 4))
        HangarButton(toolbar, text="Launch FTL", command=self.launch_ftl).pack(side="left")
        HangarButton(toolbar, text="About", command=self.open_about).pack(side="right")
        HangarButton(toolbar, text="Settings", command=self.open_settings).pack(
            side="right", padx=(0, 5)
        )

    def build_status_frame(self):
        status = self.main_section("ACTIVE SAVE", fill="x", pady=(0, 4))

        save_info = ttk.Frame(status)
        save_info.pack(anchor="w", padx=10)
        ttk.Label(save_info, textvariable=self.save_name_var).pack(side="left")
        self.active_layout_button = HangarButton(
            save_info, text="Ship Layout", command=self.open_active_layout_window
        )
        self.active_layout_button.pack(side="left", padx=(8, 0))

        active_path = (
            self.save_manager.active_save
        )

        ttk.Label(
            status,
            text=str(active_path)
        ).pack(
            anchor="w",
            padx=10,
            pady=(5, 2)
        )

        self.modified_label = ttk.Label(
            status,
            text=""
        )

        self.modified_label.pack(
            anchor="w",
            padx=10
        )

        self.monitor_label = ttk.Label(
            status,
            text=""
        )

        self.monitor_label.pack(
            anchor="w",
            padx=10,
            pady=(0, 5)
        )

        self.refresh_active_status()

    def open_about(self):
        dialog = tk.Toplevel(self.root)
        dialog.title(f"About {APP_NAME}")
        dialog.transient(self.root)
        dialog.resizable(False, False)

        if self.traditional_ui:
            frame = ttk.LabelFrame(dialog, text="ABOUT", padding=6)
            body = ttk.Frame(frame, padding=14)
        else:
            frame = ttk.Frame(dialog, style="HangarGroup.TFrame", padding=6)
            heading = section_title(frame, "ABOUT")
            style_section_title(heading, self.hangar_art)
            body = ttk.Frame(frame, style="HangarWell.TFrame", padding=14)
        frame.pack(fill="both", expand=True, padx=10, pady=10)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=APP_NAME).pack(anchor="w")
        ttk.Label(body, text=f"Version {APP_VERSION}").pack(anchor="w", pady=(0, 10))
        ttk.Label(
            body, text="Archive, inspect, and restore runs from FTL: Faster Than Light.",
            wraplength=380, justify="left"
        ).pack(anchor="w")

        ttk.Label(body, text="Project by magicaljose").pack(anchor="w", pady=(10, 0))
        ttk.Label(
            body, text="FTL: Faster Than Light and its artwork are by Subset Games. "
                       "Artwork is loaded from your installed copy of FTL.",
            wraplength=380, justify="left"
        ).pack(anchor="w", pady=(4, 0))

        actions = ttk.Frame(body)
        actions.pack(fill="x", pady=(12, 0))
        HangarButton(
            actions, text="GitHub",
            command=lambda: webbrowser.open("https://github.com/magicaljose/ftl-save-manager")
        ).pack(side="left")
        close_button = HangarButton(actions, text="Close", command=dialog.destroy)
        close_button.pack(side="right")
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        dialog.wait_visibility()
        dialog.grab_set()
        close_button.focus_set()

    def launch_ftl(self):
        configured = (self.config.get("game_executable_path") or "").strip()
        try:
            path = (
                Path(configured).expanduser()
                if configured
                else find_game_executable(self.find_game_archive(), self.config["game_folder"])
            )
            if path is not None:
                launch_game(path)
                return
            detail = "FTL Save Manager couldn't find a launcher for your game installation."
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

        frame = self.main_section("SAVE NEW COPY", fill="x", pady=(0, 4))

        ttk.Label(
            frame,
            text="Folder"
        ).grid(
            row=0,
            column=0,
            padx=5,
            pady=4
        )

        self.folder_var = tk.StringVar(
            value=self.config.get("default_folder", ".")
        )

        self.folder_combo = ttk.Combobox(
            frame,
            textvariable=self.folder_var,
            values=self.save_folders,
            width=25
        )

        self.folder_combo.grid(
            row=0,
            column=1,
            padx=5,
            pady=4
        )

        HangarButton(
            frame,
            text="Quick Save",
            command=self.quick_save
        ).grid(
            row=0,
            column=2,
            padx=5
        )

        HangarButton(
            frame,
            text="Save As",
            command=self.save_as
        ).grid(
            row=0,
            column=3,
            padx=5
        )

    # ============================================================
    # Search / Filter
    # ============================================================

    def build_filter_frame(self, parent):

        frame = ttk.Frame(parent)
        frame.pack(fill="x", pady=(0, 5))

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

        tree_frame = self.main_section(fill="both", expand=True, pady=(0, 4))
        self.build_filter_frame(tree_frame)

        columns = tuple(
            key for key, _, _ in TREE_COLUMNS
        )

        self.tree = ttk.Treeview(
            tree_frame,
            columns=columns,
            show="headings",
            selectmode="extended"
        )

        fixed = font.nametofont("TkFixedFont", self.root)
        for key, title, width in TREE_COLUMNS:
            if key == "date":
                width = max(width, fixed.measure("0000-00-00 00:00:00") + 12)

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

        def sync_scrollbar(first, last):
            scrollbar.set(first, last)
            self.hide_save_preview()

        self.tree.configure(yscrollcommand=sync_scrollbar)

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
        self.tree.bind("<Motion>", self.schedule_save_preview)
        for event in ("<Leave>", "<ButtonPress>", "<Unmap>", "<Destroy>"):
            self.tree.bind(event, self.hide_save_preview)

    def schedule_save_preview(self, event):
        row = self.tree.identify_row(event.y)
        if row == self.save_hover_row:
            return
        self.hide_save_preview()
        if row and self.hangar_art:
            self.save_hover_row = row
            self.save_hover_job = self.tree.after(
                400, self.show_save_preview, row, event.x_root, event.y_root
            )

    def hide_save_preview(self, event=None):
        self.save_hover_row = ""
        if self.save_hover_job is not None:
            self.tree.after_cancel(self.save_hover_job)
            self.save_hover_job = None
        if self.save_hover_card is not None:
            self.save_hover_card.destroy()
            self.save_hover_card = None

    def show_save_preview(self, row, pointer_x, pointer_y):
        self.save_hover_job = None
        if row != self.save_hover_row or not self.tree.exists(row):
            return
        path = Path(self.tree.item(row, "tags")[0])
        meta = next((save.get("meta") for save in self.visible_saves if save["path"] == path), None)
        if meta is None:
            return
        self.ensure_hangar_art()
        if self.hangar_art is None:
            return
        gfx = meta.gfx_name
        if not gfx:
            if self.blueprints is None:
                self.blueprints = load_blueprints(self.crew_archive)
            gfx = self.blueprints.get(meta.blueprint_id, ("",))[0]
        photo = self.hangar_art.ship(gfx, (280, 175))
        if photo is None:
            return

        card = self.save_hover_card = ttk.Frame(self.root, style="HangarGroup.TFrame", padding=4)
        well = ttk.Frame(card, style="HangarWell.TFrame", padding=6)
        well.pack()
        ttk.Label(well, image=photo).pack()
        width, height = photo.width() + 20, photo.height() + 20
        x = pointer_x - self.root.winfo_rootx()
        y = pointer_y - self.root.winfo_rooty()
        x = x + 18 if x + 18 + width <= self.root.winfo_width() else x - width - 18
        y = max(0, min(y - height // 2, self.root.winfo_height() - height))
        card.place(x=max(0, x), y=y)
        card.lift()

    # ============================================================
    # Selected Save Details
    # ============================================================

    def build_details_panel(self):

        frame = self.selected_frame = self.main_section(
            "SELECTED SAVE", side="bottom", fill="x", pady=(0, 4)
        )

        self.details_var = tk.StringVar(
            value="No save selected."
        )
        if self.traditional_ui:
            self.build_traditional_details(frame)
            return
        actions = ttk.Frame(frame, padding=(10, 4))
        actions.pack(fill="x")
        self.layout_button = HangarButton(
            actions, text="Ship Layout", state="disabled", command=self.open_layout_window
        )
        self.layout_button.pack(side="right")
        HangarButton(
            actions, text="Raw Details",
            command=lambda: show_raw_details(self.root, self.details_var.get())
        ).pack(side="right", padx=(0, 6))
        self.selected_ship = ttk.Label(actions, text="No save selected.")
        self.selected_ship.pack(side="left")

    def build_traditional_details(self, frame):
        self.ship_preview_size = (300, 180)
        ship_column = ttk.Frame(frame)
        ship_column.pack(side="right", padx=10, pady=6)
        picture = ttk.Frame(ship_column, width=300, height=180)
        picture.pack()
        self.traditional_ship = ttk.Label(picture)
        self.traditional_ship.place(relx=0.5, rely=0.5, anchor="center")
        self.missing_ship_image = tk.PhotoImage(
            master=self.root, file=str(IMAGES_DIR / "missing_ship_300x180.png")
        ) if (IMAGES_DIR / "missing_ship_300x180.png").is_file() else None
        self.layout_button = ttk.Button(
            ship_column, text="Ship Layout", state="disabled", command=self.open_layout_window
        )
        self.layout_button.pack(fill="x", pady=(6, 0))

        details = ttk.Frame(frame)
        details.pack(side="left", fill="y", padx=10, pady=6)
        ttk.Label(details, textvariable=self.details_var, justify="left", font="TkFixedFont").pack(
            anchor="nw"
        )
        ttk.Button(details, text="Raw Details", command=lambda: show_raw_details(
            self.root, self.details_var.get()
        )).pack(anchor="w", pady=(6, 0))

        self.traditional_crew = ttk.Frame(frame, width=1, height=1)
        self.traditional_crew.grid_propagate(False)
        self.traditional_crew.grid_anchor("center")
        self.traditional_crew.pack(side="left", fill="both", expand=True, padx=10, pady=6)
        self.traditional_crew.bind("<Configure>", self.layout_traditional_crew)
        self.traditional_crew_labels = []
        self.traditional_crew_columns = 0

    def show_traditional_details(self, meta):
        photo = None
        if meta is not None:
            self.ensure_hangar_art()
            if self.hangar_art is not None:
                gfx = meta.gfx_name
                if not gfx:
                    if self.blueprints is None:
                        self.blueprints = load_blueprints(self.crew_archive)
                    gfx = self.blueprints.get(meta.blueprint_id, ("",))[0]
                photo = self.hangar_art.ship(gfx, self.ship_preview_size)
        if self.selected_save_path is not None and photo is None:
            photo = self.missing_ship_image
        self.traditional_ship.configure(image=photo or "")

        for label in self.traditional_crew_labels:
            label.destroy()
        self.traditional_crew_labels.clear()
        self.traditional_crew_columns = 0
        for member in (meta.crew or ()) if meta is not None else ():
            label = ttk.Label(
                self.traditional_crew, image=self.get_crew_icon(member.race), compound="top",
                text=f"{member.name}\n[{crew_species(member.race)}]", justify="center",
                anchor="center", wraplength=90,
            )
            CrewTooltip(label, member)
            self.traditional_crew_labels.append(label)
        self.layout_traditional_crew()

    def layout_traditional_crew(self, event=None):
        labels = self.traditional_crew_labels
        if not labels:
            self.traditional_crew.configure(height=1)
            return
        tile_width = max(label.winfo_reqwidth() for label in labels) + 8
        width = event.width if event is not None else self.traditional_crew.winfo_width()
        columns = min(len(labels), max(1, width // tile_width))
        if columns == self.traditional_crew_columns:
            return
        self.traditional_crew_columns = columns
        for index, label in enumerate(labels):
            row, column = divmod(index, columns)
            remaining = len(labels) - row * columns
            shift = max(0, columns - remaining)
            label.grid(row=row, column=2 * column + shift, columnspan=2, padx=4, pady=2)
        rows = (len(labels) + columns - 1) // columns
        self.traditional_crew.configure(height=rows * (max(label.winfo_reqheight() for label in labels) + 4))


    # ============================================================
    # Buttons
    # ============================================================

    def build_buttons(self):

        frame = self.main_section(side="bottom", fill="x", pady=(0, 4))

        HangarButton(
            frame,
            text="Load Selected",
            style="Primary.TButton",
            command=self.load_selected
        ).pack(
            side="left",
            padx=5
        )

        HangarButton(
            frame,
            text="Delete",
            command=self.delete_selected
        ).pack(
            side="left",
            padx=5
        )

        HangarButton(
            frame,
            text="Move",
            command=self.move_selected
        ).pack(
            side="left",
            padx=5
        )

        HangarButton(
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
        self.save_to_selected_folder(None)

    def save_to_selected_folder(self, name):
        folder = self.folder_var.get()

        try:

            saved = self.save_manager.create_manual_save(
                name,
                folder
            )

            self.status_var.set(
                f"Save created: {saved.name}"
            )

            self.refresh_tree()

        except Exception as ex:

            messagebox.showerror(
                "Save Failed",
                str(ex)
            )

    def save_as(self):

        try:
            name = self.save_manager.suggest_manual_save_name()
        except OSError as exc:
            messagebox.showerror("Save Failed", str(exc), parent=self.root)
            return

        dialog = tk.Toplevel(self.root)
        dialog.title("Save As")
        dialog.transient(self.root)
        dialog.resizable(False, False)

        border = ttk.Frame(dialog, style="HangarGroup.TFrame", padding=5)
        border.pack(fill="both", expand=True, padx=6, pady=6)
        frame = ttk.Frame(border, style="HangarWell.TFrame", padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Save name").pack(anchor="w")
        name_var = tk.StringVar(master=dialog, value=name)
        entry = ttk.Entry(frame, textvariable=name_var, width=56)
        entry.pack(fill="x", pady=(5, 10))
        entry.icursor("end")

        def save():
            name = name_var.get().strip()
            if name:
                dialog.destroy()
                self.save_to_selected_folder(name)

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x")
        HangarButton(buttons, text="Save", command=save).pack(side="right")
        HangarButton(buttons, text="Cancel", command=dialog.destroy).pack(
            side="right", padx=(0, 5)
        )
        dialog.bind("<Return>", lambda event: save())
        dialog.bind("<Escape>", lambda event: dialog.destroy())
        dialog.wait_visibility()
        dialog.grab_set()
        entry.focus_set()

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

            self.set_layout_meta(None)

            return

        focused = self.tree.focus()
        item = self.tree.item(focused if focused in selection else selection[0])

        self.selected_save_path = Path(
            item["tags"][0]
        )

        self.update_details_panel()

    def update_details_panel(self):

        if not self.selected_save_path:

            self.details_var.set(
                "No save selected."
            )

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

            self.set_layout_meta(None)

            return

        meta = selected.get("meta")

        if not meta:

            self.details_var.set(
                f"File Size: {selected['size_kb']} KB"
            )

            self.set_layout_meta(None)

            return

        self.details_var.set(
            f"{self.ship_details(meta)}\n\n"
            f"File Size:    {selected['size_kb']} KB\n"
            f"Folder:       {selected['folder']}"
        )

        self.set_layout_meta(meta)

    @staticmethod
    def ship_details(meta):
        return (
            f"Ship:         {meta.ship_class} ({meta.layout})\n"
            f"Ship Name:    {meta.ship_name}\n"
            f"Sector:       {meta.sector}\n"
            f"Difficulty:   {meta.difficulty}\n\n"
            f"Hull:         {meta.hull if meta.hull is not None else '?'}\n"
            f"Scrap:        {meta.scrap if meta.scrap is not None else '?'}\n"
            f"Fuel:         {meta.fuel if meta.fuel is not None else '?'}\n"
            f"Missiles:     {meta.missiles if meta.missiles is not None else '?'}\n"
            f"Drone Parts:  {meta.drone_parts if meta.drone_parts is not None else '?'}"
        )

    # ============================================================
    # Game archive and crew art
    # ============================================================

    def get_crew_archive(self):

        if not self.crew_archive_tried:

            self.crew_archive_tried = True

            path = self.find_game_archive()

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

    def ensure_hangar_art(self):
        archive = self.get_crew_archive()
        if archive is not None and self.hangar_art is None:
            self.hangar_art = HangarArt(self.root, archive)

    def refresh_section_headings(self):
        if self.traditional_ui:
            return
        self.ensure_hangar_art()
        self.root.hangar_art = self.hangar_art
        for label in self.section_titles:
            style_section_title(label, self.hangar_art)

        widgets = self.root.winfo_children()
        while widgets:
            widget = widgets.pop()
            if isinstance(widget, HangarButton):
                widget.refresh_lettering(self.hangar_art)
            widgets.extend(widget.winfo_children())

    def set_layout_meta(self, meta):
        self.layout_meta = meta
        self.selected_layout = None
        self.layout_error = None
        self.layout_button.configure(state="normal" if meta and meta.blueprint_id else "disabled")
        if self.traditional_ui:
            self.show_traditional_details(meta)
            return
        name = (meta.ship_name or meta.ship_class) if meta else self.details_var.get()
        lettering = self.hangar_art.heading(name, hollow=False) if meta and self.hangar_art and not self.traditional_ui else None
        self.selected_ship.configure(text=name, image=lettering or "")
        if self.selected_panels is not None:
            self.selected_panels.destroy()
            self.selected_panels = None
        if meta is None:
            return

        archive = self.get_crew_archive()
        if archive is not None:
            try:
                self.selected_layout = self.load_layout_data(archive, meta, self.selected_save_path)
            except (LayoutUnavailable, OSError) as error:
                self.layout_error = str(error)

        names, slots, icons = self.hangar_blueprints or ({}, {}, {})
        installed = self.selected_layout[2] if self.selected_layout else set()
        loadout = self.selected_layout[4] if self.selected_layout else None
        self.selected_panels = build_loadout_panels(
            self.selected_frame, self.hangar_crew(meta), loadout, installed,
            names, slots.get(meta.blueprint_id, {}), art=self.hangar_art,
            icons=icons, crew_tooltip=CrewTooltip, compact=True
        )

    def load_layout_data(self, archive, meta, save_path):
        if self.blueprints is None:
            self.blueprints = load_blueprints(archive)
        if self.hangar_blueprints is None:
            self.hangar_blueprints = read_hangar_blueprints(archive)
        layout, systems, installed, certain = load_ship_layout(
            archive, self.blueprints, meta.blueprint_id, meta.gfx_name
        )
        try:
            loadout = read_ship_loadout(save_path, meta.blueprint_id, systems, layout)
        except SaveReadError as error:
            print("SAVE SYSTEMS UNREADABLE:", error)
            loadout = None
        if loadout is not None:
            installed = {record.type for record in loadout.systems}
            certain = True
        return layout, systems, installed, certain, loadout

    def hangar_crew(self, meta):
        if meta.crew is None:
            return None
        crew = []
        for member in meta.crew:
            portrait = None
            if self.hangar_art:
                portrait = self.hangar_art.sprite(
                    f"img/people/{member.race}_base.png", size=(36, 28),
                    crop=(0, 0, CREW_SPRITE_FRAME, CREW_SPRITE_FRAME)
                )
            if portrait is None:
                portrait = self.get_crew_icon(member.race)
                if portrait is not None:
                    portrait = portrait.subsample(2)
            crew.append((member, portrait))
        return crew

    def open_layout_window(self):
        meta = self.layout_meta
        if meta is None:
            return
        if self.traditional_ui:
            self.show_save_layout(meta, self.selected_save_path, self.details_var.get())
            return
        if self.crew_archive is None:
            self.show_missing_layout_archive()
            return
        if self.selected_layout is None:
            self.show_layout_unavailable(self.layout_error)
            return
        self.show_layout_window(meta, self.selected_layout, self.details_var.get())

    def open_active_layout_window(self):
        path = self.save_manager.active_save
        meta = parse_file(path)
        if meta is None or not meta.blueprint_id:
            self.show_layout_unavailable("The current active save could not be read.")
            return
        self.show_save_layout(meta, path, self.ship_details(meta))

    def show_save_layout(self, meta, path, details):
        archive = self.get_crew_archive()
        if archive is None:
            self.show_missing_layout_archive()
            return
        try:
            layout_data = self.load_layout_data(archive, meta, path)
        except (LayoutUnavailable, OSError) as error:
            self.show_layout_unavailable(error)
            return
        self.ensure_hangar_art()
        self.show_layout_window(meta, layout_data, details)

    def show_missing_layout_archive(self):
        messagebox.showinfo(
            "Ship Layout",
            "The FTL game data file (ftl.dat) was not found.\n"
            "Set it in Settings > Paths.", parent=self.root
        )

    def show_layout_unavailable(self, detail):
        messagebox.showinfo(
            "Ship Layout", f"No layout is available for this ship.\n\n{detail}",
            parent=self.root
        )

    def show_layout_window(self, meta, layout_data, details):
        layout, systems, installed, certain, loadout = layout_data
        records = None
        if loadout is not None:
            records = {}
            for record in loadout.systems:
                records.setdefault(record.type, record)
        names, slots, icons = self.hangar_blueprints
        LayoutWindow(
            self.root, f"{meta.ship_name or meta.ship_class} - layout",
            layout, systems, installed, certain, archive=self.crew_archive,
            layout_name=self.blueprints[meta.blueprint_id][0], gfx_name=meta.gfx_name,
            records=records, loadout=loadout,
            crew=self.hangar_crew(meta), ship_name=meta.ship_name or meta.ship_class,
            equipment_names=names, equipment_slots=slots.get(meta.blueprint_id),
            details=details, art=self.hangar_art,
            equipment_icons=icons, crew_tooltip=CrewTooltip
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

                self.missing_crew_icon = tk.PhotoImage(master=self.root, width=CREW_ICON_SIZE, height=CREW_ICON_SIZE)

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

    def update_filter_values(self):

        values = [
            "All"
        ] + self.save_folders

        self.filter_combo["values"] = values

    def refresh_tree(self, rescan=True):
        if rescan:
            if self.archive_scan is not None:
                self.archive_scan_pending = True
                return
            self.archive_scan = self.archive_executor.submit(self.save_manager.scan_library)
            self.archive_poll = self.root.after(25, self.finish_archive_scan)
            return
        self.render_save_tree()

    def finish_archive_scan(self):
        if not self.archive_scan.done():
            self.archive_poll = self.root.after(25, self.finish_archive_scan)
            return

        scan = self.archive_scan
        self.archive_scan = None
        self.archive_poll = None
        if self.archive_scan_pending:
            self.archive_scan_pending = False
            self.refresh_tree()
            return

        try:
            self.all_saves, self.save_folders = scan.result()
        except OSError as error:
            self.status_var.set(f"Could not refresh save archive: {error}")
            return

        self.update_filter_values()
        self.folder_combo["values"] = self.save_folders
        if self.folder_var.get() not in self.save_folders:
            self.folder_var.set(".")
        if self.folder_filter_var.get() not in ("All", *self.save_folders):
            self.folder_filter_var.set("All")
        self.render_save_tree()
        self.refresh_active_status()

    def render_save_tree(self):
        self.hide_save_preview()

        self.selected_save_path = None

        if hasattr(self, "details_var"):

            self.details_var.set(
                "No save selected."
            )

            self.set_layout_meta(None)

        self.tree.delete(*self.tree.get_children())

        search_text = (
            self.search_var.get()
        )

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

        self.refresh_tree(rescan=False)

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
        if len(self.tree.selection()) != 1:
            messagebox.showinfo("Load Save", "Select one save to load.", parent=self.root)
            return

        save_path = self.selected_save_path
        dialog = tk.Toplevel(self.root)
        dialog.title("Load Save")
        dialog.transient(self.root)
        dialog.resizable(False, False)

        border = ttk.Frame(dialog, style="HangarGroup.TFrame", padding=5)
        border.pack(fill="both", expand=True, padx=6, pady=6)
        frame = ttk.Frame(border, style="HangarWell.TFrame", padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Replace the active save with this archived run?").pack(anchor="w")
        ttk.Label(frame, text=save_path.name, wraplength=420).pack(anchor="w", pady=(4, 10))

        backup = tk.BooleanVar(master=dialog, value=self.config.get("backup_before_load", True))
        ttk.Checkbutton(
            frame, text="Back up the current active save first", variable=backup
        ).pack(anchor="w", pady=(0, 12))

        def load():
            create_backup = backup.get()
            dialog.destroy()
            try:
                self.save_manager.load_save(save_path, backup_before_load=create_backup)
                self.refresh_active_status()
                self.status_var.set("Save loaded.")
            except Exception as ex:
                messagebox.showerror("Load Failed", str(ex), parent=self.root)

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x")
        HangarButton(buttons, text="Load", command=load).pack(side="right")
        cancel = HangarButton(buttons, text="Cancel", command=dialog.destroy)
        cancel.pack(side="right", padx=(0, 5))
        dialog.bind("<Escape>", lambda event: dialog.destroy())
        dialog.wait_visibility()
        dialog.grab_set()
        cancel.focus_set()

    def double_click_load(self, event):

        row = self.tree.identify_row(event.y)
        if row and self.tree.selection() == (row,):
            self.load_selected()

    def selected_archive_paths(self):
        return tuple(Path(self.tree.item(row, "tags")[0]) for row in self.tree.selection())

    def apply_to_saves(self, paths, operation):
        failures = []
        for path in paths:
            try:
                operation(path)
            except OSError as error:
                failures.append(f"{path.name}: {error}")
        self.refresh_tree()
        return len(paths) - len(failures), failures

    def delete_selected(self):
        paths = self.selected_archive_paths()
        if not paths:
            return

        target = paths[0].name if len(paths) == 1 else f"{len(paths)} selected saves"
        if not messagebox.askyesno("Delete Saves", f"Permanently delete {target}?",
                                   default="no", parent=self.root):
            return

        count, failures = self.apply_to_saves(paths, self.save_manager.delete_save)
        self.status_var.set(f"Deleted {count} of {len(paths)} selected.")
        if failures:
            messagebox.showerror("Delete Failed", "\n".join(failures), parent=self.root)

    def move_selected(self):
        paths = self.selected_archive_paths()
        if not paths:
            messagebox.showinfo("No Save Selected", "Select a save first.", parent=self.root)
            return

        dialog = tk.Toplevel(self.root)

        dialog.title("Move Saves")
        dialog.resizable(False, False)

        dialog.transient(self.root)
        dialog.grab_set()

        target = paths[0].name if len(paths) == 1 else f"{len(paths)} selected saves"
        ttk.Label(dialog, text=f"You're about to move {target}.", wraplength=400).pack(
            anchor="w", padx=15, pady=(12, 0)
        )

        ttk.Label(
            dialog,
            text="Select destination folder:",
            font="TkFixedFont"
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
            font="TkFixedFont"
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

            count, failures = self.apply_to_saves(
                paths, lambda path: self.save_manager.move_save(path, target_folder)
            )
            dialog.destroy()
            self.status_var.set(f"Moved {count} of {len(paths)} selected to {target_folder}.")
            if failures:
                messagebox.showerror("Move Failed", "\n".join(failures), parent=self.root)

        HangarButton(
            button_frame,
            text="Move",
            command=perform_move
        ).pack(
            side="right",
            padx=5
        )

        HangarButton(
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

        if self.config["profile_autobackup_enabled"]:
            try:
                backup = backup_profile(
                    self.config["active_save_path"],
                    self.config["archive_root"],
                    only_if_changed=True,
                )
                if backup is not None:
                    self.status_var.set(f"Profile backup created: {backup.name}")
            except (OSError, ValueError):
                pass

        self.refresh_save_name()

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

    def refresh_save_name(self):
        details = self.save_manager.active_save_details()
        self.save_name_var.set(details)
        self.active_layout_button.configure(state="normal" if details else "disabled")

    def refresh_active_status(self):
        self.refresh_save_name()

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

    def find_game_archive(self):
        return find_archive(
            self.config["game_folder"], legacy_archive=self.config.get("ftl_dat_path")
        )

    def prompt_for_ftl_data(self):
        if self.find_game_archive() is not None:
            return

        if messagebox.askyesno(
            "FTL Game Data",
            "FTL Save Manager couldn't find ftl.dat. You can still save "
            "and restore runs. Ship artwork, crew portraits, and ship "
            "layouts need the game data file.\n\n"
            "Open Settings → Paths to select your FTL installation folder?",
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
        self.hangar_blueprints = None
        self.hangar_art = None
        self.refresh_section_headings()

        self.save_manager = SaveManager(
            self.config
        )

        self.all_saves = []
        self.save_folders = ["."]
        self.folder_var.set(self.config.get("default_folder", "."))
        self.render_save_tree()

        self.refresh_tree()

    # ============================================================
    # Shutdown
    # ============================================================

    def on_close(self):
        if self.archive_poll is not None:
            self.root.after_cancel(self.archive_poll)
        self.archive_executor.shutdown(wait=False, cancel_futures=True)
        self.save_window_state()

        save_config(
            self.config
        )

        if self.archive_scan is None or self.archive_scan.done():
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
