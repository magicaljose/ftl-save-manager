import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox

from .config import DEFAULT_CONFIG, save_config
from .game_launcher import is_game_executable


class SettingsDialog(tk.Toplevel):

    def __init__(self, parent, config, *, save_folders=(".",), show_paths=False):

        super().__init__(parent)

        self.parent = parent
        self.config_data = config
        self.save_folders = save_folders

        self.title("Settings")
        self.geometry("700x500")
        self.resizable(False, False)

        self.transient(parent)
        self.grab_set()

        self.build_ui(show_paths=show_paths)

    # ============================================================
    # UI
    # ============================================================

    def build_ui(self, *, show_paths):

        notebook = ttk.Notebook(self)

        notebook.pack(
            fill="both",
            expand=True,
            padx=10,
            pady=10
        )

        self.general_tab = ttk.Frame(notebook)
        self.autosave_tab = ttk.Frame(notebook)
        self.paths_tab = ttk.Frame(notebook)

        notebook.add(
            self.general_tab,
            text="General"
        )

        notebook.add(
            self.autosave_tab,
            text="Autosaves"
        )

        notebook.add(
            self.paths_tab,
            text="Paths"
        )

        if show_paths:
            notebook.select(self.paths_tab)

        self.build_general_tab()
        self.build_autosave_tab()
        self.build_paths_tab()

        button_frame = ttk.Frame(self)

        button_frame.pack(
            fill="x",
            padx=10,
            pady=(0, 10)
        )

        ttk.Button(
            button_frame,
            text="Save",
            command=self.save_settings
        ).pack(
            side="right",
            padx=5
        )

        ttk.Button(
            button_frame,
            text="Cancel",
            command=self.destroy
        ).pack(
            side="right"
        )

    # ============================================================
    # General
    # ============================================================

    def build_general_tab(self):

        frame = self.general_tab

        default_folder = self.config_data.get("default_folder", ".")
        self.default_folder_var = tk.StringVar(
            value=default_folder if default_folder in self.save_folders else "."
        )

        self.remember_name_var = tk.BooleanVar(
            value=self.config_data.get(
                "remember_last_save_name",
                True
            )
        )

        self.backup_before_load_var = tk.BooleanVar(
            value=self.config_data.get(
                "backup_before_load",
                True
            )
        )

        ttk.Label(
            frame,
            text="Default Save Folder"
        ).grid(
            row=0,
            column=0,
            sticky="w",
            padx=10,
            pady=(10, 5)
        )

        ttk.Combobox(
            frame,
            textvariable=self.default_folder_var,
            values=self.save_folders,
            state="readonly",
            width=37
        ).grid(
            row=1,
            column=0,
            padx=10,
            sticky="w"
        )

        ttk.Checkbutton(
            frame,
            text="Remember Last Save Name",
            variable=self.remember_name_var
        ).grid(
            row=2,
            column=0,
            sticky="w",
            padx=10,
            pady=(20, 5)
        )

        ttk.Checkbutton(
            frame,
            text="Create Backup Before Loading Save",
            variable=self.backup_before_load_var
        ).grid(
            row=3,
            column=0,
            sticky="w",
            padx=10,
            pady=5
        )

    # ============================================================
    # Autosaves
    # ============================================================

    def build_autosave_tab(self):

        frame = self.autosave_tab

        self.autosaves_enabled_var = tk.BooleanVar(
            value=self.config_data.get(
                "autosaves_enabled",
                True
            )
        )

        self.max_autosaves_var = tk.IntVar(
            value=self.config_data.get(
                "max_autosaves",
                DEFAULT_CONFIG["max_autosaves"]
            )
        )

        self.check_interval_var = tk.IntVar(
            value=self.config_data.get(
                "check_interval_seconds",
                DEFAULT_CONFIG["check_interval_seconds"]
            )
        )

        self.cooldown_var = tk.IntVar(
            value=self.config_data.get(
                "minimum_autosave_interval_seconds",
                DEFAULT_CONFIG["minimum_autosave_interval_seconds"]
            )
        )

        self.name_style_var = tk.StringVar(
            value=self.config_data.get(
                "autosave_name_style",
                "readable"
            )
        )

        ttk.Checkbutton(
            frame,
            text="Enable Autosaves",
            variable=self.autosaves_enabled_var
        ).grid(
            row=0,
            column=0,
            sticky="w",
            padx=10,
            pady=(10, 20)
        )

        ttk.Label(
            frame,
            text="Autosave Check Interval (seconds)"
        ).grid(
            row=1,
            column=0,
            sticky="w",
            padx=10
        )

        ttk.Entry(
            frame,
            textvariable=self.check_interval_var,
            width=10
        ).grid(
            row=2,
            column=0,
            sticky="w",
            padx=10,
            pady=(0, 15)
        )

        ttk.Label(
            frame,
            text="Minimum Time Between Autosaves (seconds)"
        ).grid(
            row=3,
            column=0,
            sticky="w",
            padx=10
        )

        ttk.Entry(
            frame,
            textvariable=self.cooldown_var,
            width=10
        ).grid(
            row=4,
            column=0,
            sticky="w",
            padx=10,
            pady=(0, 15)
        )

        ttk.Label(
            frame,
            text="Maximum Autosaves To Keep"
        ).grid(
            row=5,
            column=0,
            sticky="w",
            padx=10
        )

        ttk.Entry(
            frame,
            textvariable=self.max_autosaves_var,
            width=10
        ).grid(
            row=6,
            column=0,
            sticky="w",
            padx=10
        )

        ttk.Label(
            frame,
            text="Autosave File Naming"
        ).grid(
            row=7,
            column=0,
            sticky="w",
            padx=10,
            pady=(15, 0)
        )

        ttk.Combobox(
            frame,
            textvariable=self.name_style_var,
            values=["readable", "compact"],
            state="readonly",
            width=12
        ).grid(
            row=8,
            column=0,
            sticky="w",
            padx=10
        )

        ttk.Label(
            frame,
            text=(
                "readable: Engi Cruiser B - Sector 5 - <time>.sav\n"
                "compact:  Engi_B_Sector5_<time>.sav"
            ),
            foreground="gray"
        ).grid(
            row=9,
            column=0,
            sticky="w",
            padx=10,
            pady=(3, 0)
        )

    # ============================================================
    # Paths
    # ============================================================

    def build_paths_tab(self):

        frame = self.paths_tab
        frame.columnconfigure(0, weight=1)

        self.active_save_var = tk.StringVar(
            value=self.config_data.get(
                "active_save_path",
                ""
            )
        )

        self.archive_root_var = tk.StringVar(
            value=self.config_data.get(
                "archive_root",
                ""
            )
        )

        self.ftl_dat_var = tk.StringVar(
            value=self.config_data.get(
                "ftl_dat_path",
                ""
            )
        )

        ttk.Label(
            frame,
            text="FTL continue.sav Location"
        ).grid(
            row=0,
            column=0,
            sticky="w",
            padx=10,
            pady=(10, 5)
        )

        ttk.Entry(
            frame,
            textvariable=self.active_save_var,
            width=1
        ).grid(
            row=1,
            column=0,
            padx=(10, 5),
            sticky="ew"
        )

        ttk.Button(
            frame,
            text="Browse",
            command=self.browse_active_save
        ).grid(
            row=1,
            column=1,
            padx=5
        )

        ttk.Label(
            frame,
            text="Save Archive Root"
        ).grid(
            row=2,
            column=0,
            sticky="w",
            padx=10,
            pady=(20, 5)
        )

        ttk.Entry(
            frame,
            textvariable=self.archive_root_var,
            width=1
        ).grid(
            row=3,
            column=0,
            padx=(10, 5),
            sticky="ew"
        )

        ttk.Button(
            frame,
            text="Browse",
            command=self.browse_archive_root
        ).grid(
            row=3,
            column=1,
            padx=5
        )

        ttk.Label(
            frame,
            text="FTL Game Data File (ftl.dat) - for crew and ship pictures"
        ).grid(
            row=4,
            column=0,
            sticky="w",
            padx=10,
            pady=(20, 5)
        )

        ttk.Entry(
            frame,
            textvariable=self.ftl_dat_var,
            width=1
        ).grid(
            row=5,
            column=0,
            padx=(10, 5),
            sticky="ew"
        )

        ttk.Button(
            frame,
            text="Browse",
            command=self.browse_ftl_dat
        ).grid(
            row=5,
            column=1,
            padx=5
        )

        ttk.Label(
            frame,
            text=(
                "Leave empty to look in the usual Steam / GOG "
                "install folders."
            ),
            foreground="gray"
        ).grid(
            row=6,
            column=0,
            sticky="w",
            padx=10,
            pady=(3, 0)
        )

        self.game_executable_var = tk.StringVar(
            value=self.config_data.get("game_executable_path", "")
        )
        ttk.Label(frame, text="FTL Game Executable").grid(
            row=7, column=0, sticky="w", padx=10, pady=(20, 5)
        )
        ttk.Entry(frame, textvariable=self.game_executable_var, width=1).grid(
            row=8, column=0, sticky="ew", padx=(10, 5)
        )
        ttk.Button(frame, text="Browse", command=self.browse_game_executable).grid(
            row=8, column=1, padx=5
        )
        ttk.Label(
            frame, text="Leave empty to look next to ftl.dat.", foreground="gray"
        ).grid(row=9, column=0, sticky="w", padx=10, pady=(3, 0))

    # ============================================================
    # Browse Helpers
    # ============================================================

    def browse_active_save(self):

        path = filedialog.askopenfilename(
            title="Select continue.sav",
            filetypes=[
                ("FTL Save", "*.sav"),
                ("All Files", "*.*")
            ]
        )

        if path:

            self.active_save_var.set(
                path
            )

    def browse_archive_root(self):

        path = filedialog.askdirectory(
            title="Select FTL Save Archive Root"
        )

        if path:

            self.archive_root_var.set(
                path
            )

    def browse_ftl_dat(self):

        path = filedialog.askopenfilename(
            title="Select FTL's ftl.dat",
            filetypes=[
                ("FTL data", "*.dat"),
                ("All Files", "*.*")
            ]
        )

        if path:

            self.ftl_dat_var.set(
                path
            )

    def browse_game_executable(self):
        filetypes = [("Windows executable", "*.exe")] if sys.platform == "win32" else [
            ("All files", "*")
        ]
        path = filedialog.askopenfilename(
            title="Select the FTL Game Executable", filetypes=filetypes, parent=self
        )
        if path:
            self.game_executable_var.set(path)

    # ============================================================
    # Validation
    # ============================================================

    def validate(self):

        try:

            if self.max_autosaves_var.get() < 1:
                raise ValueError

            if self.check_interval_var.get() < 1:
                raise ValueError

            if self.cooldown_var.get() < 1:
                raise ValueError

        except Exception:

            messagebox.showerror(
                "Validation Error",
                "Autosave settings must be positive numbers."
            )

            return False

        game_path = self.game_executable_var.get().strip()
        if game_path:
            try:
                valid_game_path = is_game_executable(Path(game_path).expanduser())
            except (OSError, RuntimeError):
                valid_game_path = False
            if not valid_game_path:
                messagebox.showerror(
                    "Invalid FTL Game Path",
                    "Select the FTL executable or clear the path to use automatic detection.",
                    parent=self,
                )
                return False
        return True

    # ============================================================
    # Save
    # ============================================================

    def save_settings(self):

        if not self.validate():
            return

        self.config_data[
            "default_folder"
        ] = self.default_folder_var.get().strip()

        self.config_data[
            "remember_last_save_name"
        ] = self.remember_name_var.get()

        self.config_data[
            "backup_before_load"
        ] = self.backup_before_load_var.get()

        self.config_data[
            "autosaves_enabled"
        ] = self.autosaves_enabled_var.get()

        self.config_data[
            "max_autosaves"
        ] = self.max_autosaves_var.get()

        self.config_data[
            "check_interval_seconds"
        ] = self.check_interval_var.get()

        self.config_data[
            "minimum_autosave_interval_seconds"
        ] = self.cooldown_var.get()

        self.config_data[
            "autosave_name_style"
        ] = self.name_style_var.get()

        self.config_data[
            "active_save_path"
        ] = self.active_save_var.get().strip()

        self.config_data[
            "archive_root"
        ] = self.archive_root_var.get().strip()

        self.config_data[
            "ftl_dat_path"
        ] = self.ftl_dat_var.get().strip()

        self.config_data["game_executable_path"] = self.game_executable_var.get().strip()

        save_config(
            self.config_data
        )

        self.destroy()
