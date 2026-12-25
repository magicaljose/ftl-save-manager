import tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox

from .config import DEFAULT_CONFIG, save_config
from .save_manager import PROFILE_BACKUP_FOLDER, backup_profile, restore_profile
from .ui_theme import HangarButton


class SettingsDialog(tk.Toplevel):

    def __init__(self, parent, config, *, save_folders=(".",), show_paths=False):

        super().__init__(parent)

        self.parent = parent
        self.config_data = config
        self.save_folders = save_folders

        self.title("Settings")
        self.minsize(700, 500)

        self.transient(parent)
        self.grab_set()

        self.build_ui(show_paths=show_paths)

    # ============================================================
    # UI
    # ============================================================

    def build_ui(self, *, show_paths):

        notebook = ttk.Notebook(self)

        # Only the tabs shrink when space is tight. Keep the actions visible.
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        notebook.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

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

        button_frame.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 10))

        HangarButton(
            button_frame,
            text="Save",
            command=self.save_settings
        ).pack(
            side="right",
            padx=5
        )

        HangarButton(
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
        self.ui_mode_var = tk.StringVar(value=self.config_data.get("ui_mode", "Hangar"))
        ttk.Label(frame, text="Main window appearance (applies after restart)").grid(
            row=4, column=0, sticky="w", padx=10, pady=(12, 4)
        )
        ttk.Combobox(
            frame, textvariable=self.ui_mode_var, values=("Hangar", "Traditional"),
            state="readonly", width=20,
        ).grid(row=5, column=0, sticky="w", padx=10)

        default_folder = self.config_data.get("default_folder", ".")
        self.default_folder_var = tk.StringVar(
            value=default_folder if default_folder in self.save_folders else "."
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
            text="Check the load backup option by default",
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

        self.profile_autobackup_var = tk.BooleanVar(
            value=self.config_data.get("profile_autobackup_enabled", False)
        )

        profile_frame = ttk.LabelFrame(frame, text="Profile Backups", padding=10)
        profile_frame.grid(row=7, column=0, columnspan=2, sticky="ew", padx=10, pady=(16, 0))
        frame.columnconfigure(1, weight=1)

        ttk.Checkbutton(
            profile_frame,
            text="Back up automatically when the profile changes",
            variable=self.profile_autobackup_var,
        ).grid(row=0, column=0, sticky="w")
        ttk.Label(
            profile_frame,
            text="Copies ae_prof.sav to the Profile Backups folder in your save archive.",
        ).grid(row=1, column=0, sticky="w", pady=(4, 8))

        profile_buttons = ttk.Frame(profile_frame)
        profile_buttons.grid(row=2, column=0, sticky="w")
        HangarButton(
            profile_buttons, text="Back Up Now", lettering_width=200, command=self.back_up_profile
        ).pack(side="left")
        HangarButton(
            profile_buttons, text="Restore Profile", lettering_width=200, command=self.restore_profile_backup
        ).pack(side="left", padx=(8, 0))

        self.profile_backup_status = tk.StringVar()
        ttk.Label(
            profile_frame, textvariable=self.profile_backup_status, wraplength=600
        ).grid(row=3, column=0, sticky="w", pady=(4, 0))

    def back_up_profile(self):
        try:
            archive_root = self.archive_root_var.get().strip()
            if not archive_root:
                raise ValueError("Set a save archive root in the Paths tab.")
            backup = backup_profile(
                self.active_save_var.get().strip(),
                archive_root,
            )
        except (OSError, ValueError) as exc:
            self.profile_backup_status.set("")
            messagebox.showerror("Profile Backup", str(exc), parent=self)
            return

        self.profile_backup_status.set(f"Backed up to Profile Backups/{backup.name}")

    def restore_profile_backup(self):
        archive_root = self.archive_root_var.get().strip()
        active_save = self.active_save_var.get().strip()
        if not archive_root or not active_save:
            messagebox.showerror(
                "Restore Profile", "Set the archive root and continue.sav location in the Paths tab.",
                parent=self,
            )
            return
        folder = Path(archive_root).expanduser() / PROFILE_BACKUP_FOLDER
        if not folder.is_dir():
            messagebox.showinfo("Restore Profile", "No Profile Backups folder exists yet.", parent=self)
            return
        selected = filedialog.askopenfilename(
            parent=self, title="Choose an FTL profile backup", initialdir=folder,
            filetypes=[("FTL profile backups", "ae_prof*.sav")],
        )
        if not selected:
            return
        if not messagebox.askyesno(
            "Restore Profile",
            f"Close FTL before restoring.\n\nRestore {Path(selected).name}? "
            "The current profile will be backed up first if it contains data.",
            default=messagebox.NO, parent=self,
        ):
            return
        try:
            destination = restore_profile(active_save, archive_root, selected)
        except (OSError, ValueError) as exc:
            self.profile_backup_status.set("")
            messagebox.showerror("Restore Profile Failed", str(exc), parent=self)
            return
        self.profile_backup_status.set(f"Restored {destination} from {Path(selected).name}.")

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

        self.game_folder_var = tk.StringVar(value=self.config_data["game_folder"])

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

        HangarButton(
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

        HangarButton(
            frame,
            text="Browse",
            command=self.browse_archive_root
        ).grid(
            row=3,
            column=1,
            padx=5
        )

        ttk.Label(frame, text="FTL Installation Folder").grid(
            row=4, column=0, sticky="w", padx=10, pady=(20, 5)
        )
        ttk.Entry(frame, textvariable=self.game_folder_var, width=1).grid(
            row=5, column=0, sticky="ew", padx=(10, 5)
        )
        HangarButton(frame, text="Browse", command=self.browse_game_folder).grid(
            row=5, column=1, padx=5
        )
        ttk.Label(
            frame, text="Leave empty to search common install locations.", foreground="gray"
        ).grid(row=6, column=0, sticky="w", padx=10, pady=(3, 0))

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

    def browse_game_folder(self):
        path = filedialog.askdirectory(title="Select the FTL Installation Folder", parent=self)
        if path:
            self.game_folder_var.set(path)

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

        self.config_data["profile_autobackup_enabled"] = self.profile_autobackup_var.get()

        game_folder = self.game_folder_var.get().strip()
        if game_folder and game_folder != self.config_data["game_folder"]:
            try:
                valid_folder = Path(game_folder).expanduser().is_dir()
            except (OSError, RuntimeError):
                valid_folder = False
            if not valid_folder:
                messagebox.showerror(
                    "Invalid FTL Installation Folder",
                    "Select an existing folder or clear the path to use automatic detection.",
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
        self.config_data["ui_mode"] = self.ui_mode_var.get()

        self.config_data[
            "default_folder"
        ] = self.default_folder_var.get().strip()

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
            "active_save_path"
        ] = self.active_save_var.get().strip()

        self.config_data[
            "archive_root"
        ] = self.archive_root_var.get().strip()

        game_folder = self.game_folder_var.get().strip()
        if game_folder != self.config_data["game_folder"]:
            self.config_data.pop("ftl_dat_path", None)
            self.config_data.pop("game_executable_path", None)
        self.config_data["game_folder"] = game_folder

        save_config(
            self.config_data
        )

        self.destroy()
