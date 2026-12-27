"""Hangar-inspired Tk styling shared by the save manager windows."""

import sys
from tkinter import PhotoImage, font, ttk


SHELL = "#252b2b"
MINT = "#e3f6e7"
HANGAR_RIM = "#ebf5e5"
HANGAR_INK = "#172e2d"


class HoverTooltip:
    def __init__(self, widget, text, *, wraplength=0):
        self.widget = widget
        self.pending = None
        self.popup = None
        self.text = text
        self.wraplength = wraplength
        widget.bind("<Enter>", self.schedule)
        widget.bind("<Leave>", self.leave)
        for event in ("<ButtonPress>", "<Unmap>", "<Destroy>"):
            widget.bind(event, self.hide)

    def leave(self, event):
        # Moving between a card's child elements stays inside the card.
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
                                      padding=(10, 8), relief="solid", borderwidth=1,
                                      wraplength=self.wraplength)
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


class HangarButton(ttk.Button):
    """A standard ttk button with the game's bitmap lettering when available."""

    def __init__(self, master, *, lettering_height=0, lettering_width=144, **options):
        super().__init__(master, **options)
        self.lettering_height = lettering_height
        self.lettering_width = lettering_width
        self.refresh_lettering(getattr(self._root(), "hangar_art", None))

    def refresh_lettering(self, art):
        text = self.cget("text").upper()
        normal = art.heading(text, color=HANGAR_INK, max_width=self.lettering_width, min_height=self.lettering_height) if art else None
        if normal is None:
            self.configure(image="", compound="none")
            self.lettering = ()
            return
        disabled = art.heading(text, color="#a5b9b3", max_width=self.lettering_width, min_height=self.lettering_height)
        self.lettering = (normal, disabled)
        self.configure(image=(normal, "disabled", disabled), compound="image")


def apply_theme(root):
    shell = SHELL
    field = "#111818"
    mint = MINT
    edge = "#80a49c"
    ink = "#172e2d"
    yellow = "#ffe65e"  # Fill color of the hangar’s highlighted buttons.
    muted = "#a5b9b3"

    style = ttk.Style(root)
    style.theme_use("clam")
    root.configure(background=shell)
    root.option_add("*Font", "TkFixedFont")
    root.option_add("*Toplevel.background", shell)
    root.option_add("*Listbox.background", field)
    root.option_add("*Listbox.foreground", mint)
    root.option_add("*Listbox.selectBackground", yellow)
    root.option_add("*Listbox.selectForeground", ink)
    fixed = font.nametofont("TkFixedFont", root)
    chrome = (fixed.actual("family"), 10, "bold")

    style.configure(".", background=shell, foreground=mint, bordercolor=edge,
                    lightcolor=shell, darkcolor=shell, troughcolor=field,
                    selectbackground=yellow, selectforeground=ink,
                    focuscolor=edge, font="TkFixedFont")
    style.configure("TLabelframe", borderwidth=3, relief="solid")
    style.configure("TLabelframe.Label", font=chrome, background=shell,
                    foreground=mint, padding=(8, 2))
    style.configure("TEntry", fieldbackground=field, insertcolor=mint, padding=4, font="TkFixedFont")
    style.configure("TCombobox", fieldbackground=field, arrowcolor=mint, padding=3, font="TkFixedFont")
    style.map("TCombobox", fieldbackground=[("readonly", field)])
    style.configure("TCheckbutton", background=shell, indicatorbackground=field)
    style.map("TCheckbutton", background=[("active", shell), ("focus", shell)],
              indicatorbackground=[("disabled", shell), ("selected", mint), ("!selected", field)])
    style.configure("Treeview", background=shell, fieldbackground=shell,
                    rowheight=max(23, fixed.metrics("linespace") + 5), borderwidth=2,
                    font="TkFixedFont")
    style.map("Treeview", background=[("selected", yellow)],
              foreground=[("selected", ink)])
    style.configure("Treeview.Heading", background=mint, foreground=ink,
                    font=chrome, padding=(4, 5))
    style.map("Treeview.Heading", background=[("active", yellow)])
    style.configure("TNotebook.Tab", font=chrome, padding=(10, 5))
    style.map("TNotebook.Tab", background=[("selected", mint)],
              foreground=[("selected", ink)])
    style.configure("Status.TLabel", background=field, foreground=muted,
                    padding=(10, 4))

    if sys.platform == "win32":
        # Tk's image borders tile their center across the widget. Large
        # panels make Windows repaints prohibitively expensive.
        style.configure("HangarGroup.TFrame", background=HANGAR_RIM,
                        borderwidth=3, relief="solid")
        style.configure("HangarWell.TFrame", background=shell,
                        borderwidth=3, relief="sunken")
        for name, fill in (("TButton", mint), ("Primary.TButton", yellow)):
            style.configure(name, background=fill, foreground=ink,
                            font=chrome, padding=(12, 5), focuscolor=ink)
            style.map(name, background=[("disabled", "#354240"), ("active", yellow)],
                      foreground=[("disabled", muted)])
        return

    # Nine-slice faces preserve the angled corners and bevel when stretched.
    def beveled_face(*layers, background=None):
        size = 23
        image = PhotoImage(master=root, width=size, height=size)
        if background:
            image.put(background, to=(0, 0, size, size))
        for depth, corner, side, top, bottom in layers:
            for y in range(depth, size - depth):
                distance = min(y - depth, size - 1 - depth - y)
                inset = depth + max(0, corner - distance)
                color = side
                if y < depth + 2:
                    color = top
                elif y >= size - depth - 2:
                    color = bottom
                image.put(color, to=(inset, y, size - inset, y + 1))
        return image

    panel_face = beveled_face(
        (0, 7, "#718c85", "#899f98", "#526c68"),
        (1, 6, mint, "#f3fff0", "#b9d7c9"),
        (4, 4, "#49625b", "#344742", "#608079"),
        (5, 3, shell, shell, shell),
    )
    style.element_create("HangarFrame.border", "image", panel_face,
                         border=8, padding=3, sticky="nsew")
    style.layout("TLabelframe", [("HangarFrame.border", {"sticky": "nsew"})])

    def button_face(fill, light, shade, rim=mint):
        return beveled_face(
            (0, 7, rim, rim, "#7c9c92"),
            (2, 5, "#263e3d", "#263e3d", "#1b2b2b"),
            (4, 4, fill, light, shade),
            (5, 3, fill, fill, fill),
        )

    normal = button_face(mint, "#f9fff0", "#a4c6b8")
    highlighted = button_face(yellow, "#fff4a1", "#c5a646")
    pressed = button_face(yellow, "#c5a646", "#fff4a1")
    disabled = button_face("#354240", "#596e68", "#283a35", "#8ba297")
    # Tk references image names, so keep the Python objects alive with the window.
    group_face = beveled_face(
        (0, 9, "#527b79", "#608c89", "#426b69"),
        (1, 8, "#a2d0c7", "#b6e3d8", "#88b8ae"),
        (3, 6, HANGAR_RIM, HANGAR_RIM, HANGAR_RIM),
    )
    well_face = beveled_face(
        (0, 8, "#9fccc1", "#abd7cb", "#90bcb2"),
        (1, 7, "#507a76", "#618b85", "#416864"),
        (3, 5, "#294340", "#375450", "#253d3b"),
        (4, 4, shell, shell, shell),
        background=HANGAR_RIM,
    )
    root.hangar_faces = (panel_face, normal, highlighted, pressed, disabled, group_face, well_face)
    for name, face in (("HangarGroup", group_face), ("HangarWell", well_face)):
        element = name + ".border"
        style.element_create(element, "image", face, border=10, sticky="nsew")
        style.layout(name + ".TFrame", [(element, {"sticky": "nsew"})])
    for name, default in (("TButton", normal), ("Primary.TButton", highlighted)):
        face = f"{name}.face"
        style.element_create(face, "image", default, ("disabled", disabled),
                             ("pressed", pressed), ("selected", highlighted),
                             ("active", highlighted),
                             border=8, sticky="nsew")
        style.layout(name, [(face, {"sticky": "nsew", "children": [
            ("Button.focus", {"sticky": "nsew", "children": [
                ("Button.padding", {"sticky": "nsew", "children": [
                    ("Button.label", {"sticky": "nsew"}),
                ]}),
            ]}),
        ]})])
        style.configure(name, font=chrome, foreground=ink, padding=(12, 5),
                        focuscolor=ink, focusthickness=1)
        style.map(name, foreground=[("disabled", muted)])
