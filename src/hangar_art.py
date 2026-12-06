"""Read UI art and bitmap lettering directly from the installed game archive."""

import base64
from dataclasses import dataclass
from io import BytesIO
import struct
import tkinter as tk

from .ui_theme import MINT

try:
    from PIL import Image, ImageTk
except ImportError:
    Image = ImageTk = None


@dataclass(frozen=True)
class EquipmentSprite:
    path: str
    crop: tuple[int, int, int, int] | None = None
    turn_right: bool = False
    overlays: tuple[tuple[str, tuple[int, int, int, int] | None], ...] = ()


class HangarArt:
    def __init__(self, master, archive):
        self.master = master
        self.archive = archive
        self.images = {}
        self.fonts = {
            name: self._read_heading_font(name) for name in ("HL2", "c&cnew")
        } if Image is not None else {}

    def ship(self, gfx_name, size):
        if gfx_name:
            return self.sprite(f"img/ship/{gfx_name}_base.png", size=size, upscale=False)
        return None

    def equipment(self, sprite, size):
        return self.sprite(sprite.path, size=size, crop=sprite.crop,
                           turn_right=sprite.turn_right, overlays=sprite.overlays, upscale=False)

    def sprite(self, path, *, size=None, crop=None, turn_right=False, overlays=(), upscale=True):
        key = (path, size, crop, turn_right, overlays, upscale)
        if key not in self.images:
            raw = self.archive.read(path)
            photo = None
            if raw:
                try:
                    if size and Image is not None:
                        picture = Image.open(BytesIO(raw)).convert("RGBA")
                        if crop is not None:
                            left, top, right, bottom = crop
                            picture = picture.crop((left, top, min(right, picture.width),
                                                    min(bottom, picture.height)))
                        for layer_path, layer_crop in overlays:
                            self._composite_layer(picture, layer_path, layer_crop)
                        if turn_right:
                            picture = picture.transpose(Image.Transpose.ROTATE_270)
                        bounds = picture.getbbox()
                        if bounds:
                            picture = picture.crop(bounds)
                        width, height = size if isinstance(size, tuple) else (size, size)
                        scale = min(width / picture.width, height / picture.height)
                        if not upscale:
                            scale = min(1, scale)
                        dimensions = tuple(max(1, round(n * scale)) for n in picture.size)
                        picture = picture.resize(dimensions, Image.Resampling.NEAREST)
                        photo = ImageTk.PhotoImage(picture, master=self.master)
                    else:
                        photo = tk.PhotoImage(master=self.master, data=base64.b64encode(raw))
                        if crop is not None:
                            frame = tk.PhotoImage(master=self.master)
                            left, top, right, bottom = crop
                            frame.tk.call(frame.name, "copy", photo.name, "-from", left, top,
                                          min(right, photo.width()), min(bottom, photo.height()))
                            photo = frame
                        if size:
                            width, height = size if isinstance(size, tuple) else (size, size)
                            factor = max((photo.width() + width - 1) // width,
                                         (photo.height() + height - 1) // height)
                            photo = photo.subsample(max(1, factor))
                except (OSError, ValueError, tk.TclError):
                    pass
            self.images[key] = photo
        return self.images[key]

    def _composite_layer(self, picture, path, crop):
        raw = self.archive.read(path)
        if not raw:
            return
        try:
            layer = Image.open(BytesIO(raw)).convert("RGBA")
            if crop:
                left, top, right, bottom = crop
                layer = layer.crop((left, top, min(right, layer.width), min(bottom, layer.height)))
            picture.alpha_composite(layer)
        except (OSError, ValueError):
            # A missing or incompatible overlay still leaves the base sprite.
            pass

    def _read_heading_font(self, name):
        # FONT and TEX section layout documented by D-side's ftl_font.
        data = self.archive.read(f"fonts/{name}.font")
        if not data or len(data) < 24 or data[:4] != b"FONT":
            return None
        count, _, offset = struct.unpack_from(">HHI", data, 12)
        if not 24 + count * 16 <= offset <= len(data) - 32:
            return None
        if data[offset:offset + 4] != b"TEX\n":
            return None
        width, height = struct.unpack_from(">HH", data, offset + 8)
        pixels = data[offset + 32:]
        if not width or not height or len(pixels) != width * height:
            return None
        atlas = Image.frombytes("L", (width, height), pixels)
        glyphs = {}
        for code, x, y, w, h, baseline, before, after in struct.iter_unpack(
            ">IHHBBbhhx", data[24:24 + 16 * count]
        ):
            if x + w <= width and y + h <= height:
                glyphs[code] = (atlas.crop((x, y, x + w, y + h)), baseline, before, after)
        return glyphs

    def heading(self, text, *, hollow=True, scale=None, max_width=None, color=None, min_height=0):
        font = self.fonts.get("HL2" if hollow else "c&cnew")
        if not text or not font or any(ord(char) not in font for char in text):
            return None
        scale = scale if scale is not None else (2 if hollow else 3)
        color = color or (MINT if hollow else "#ffffff")
        key = (text, hollow, scale, max_width, color, min_height)
        if key not in self.images:
            glyphs = [font[ord(char)] for char in text]
            visible = [(glyph, baseline) for glyph, baseline, _, _ in glyphs
                       if glyph.width and glyph.height]
            if not visible:
                return None
            top = max(baseline for _, baseline in visible)
            bottom = max(glyph.height - baseline for glyph, baseline in visible)
            width = sum(glyph.width + max(1, before + after) for glyph, _, before, after in glyphs)
            mask = Image.new("L", (width, top + bottom))
            x = 0
            for glyph, baseline, before, after in glyphs:
                if glyph.width and glyph.height:
                    mask.paste(glyph, (x + max(0, before), top - baseline))
                x += glyph.width + max(1, before + after)
            if max_width is not None:
                scale = min(scale, max_width / mask.width)
            mask = mask.resize((max(1, round(mask.width * scale)), max(1, round(mask.height * scale))),
                               Image.Resampling.NEAREST)
            if mask.height < min_height:
                padded = Image.new("L", (mask.width, min_height))
                padded.paste(mask, (0, (min_height - mask.height) // 2))
                mask = padded
            picture = Image.new("RGBA", mask.size, color)
            picture.putalpha(mask)
            self.images[key] = ImageTk.PhotoImage(picture, master=self.master)
        return self.images[key]
