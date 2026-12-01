"""TestIT branding: logo loading/cropping. No Streamlit import, so reports can use it too.

Put your logo at  media/logo.jfif  (any PNG/JPG/JFIF works). If it is missing the app still runs.
"""
from __future__ import annotations

import base64
import functools
import io
from pathlib import Path

from PIL import Image, ImageDraw

from config import BASE_DIR

APP_NAME = "TestIT"
TAGLINE = "AI-powered ISTQB test automation"
ACCENT = "#BC3F05"
ACCENT_DARK = "#8F2F03"
ACCENT_LIGHT = "#FDEEE6"
LOGO_CANDIDATES = [BASE_DIR / "media" / n for n in ("logo.jfif", "logo.png", "logo.jpg", "logo.jpeg")]


@functools.lru_cache(maxsize=1)
def logo_image() -> Image.Image | None:
    """Logo cropped to the rounded square, outside corners made transparent."""
    for path in LOGO_CANDIDATES:
        if path.exists():
            try:
                img = Image.open(path).convert("RGBA")
            except Exception:
                continue
            bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
            diff = Image.composite(Image.new("L", img.size, 255), Image.new("L", img.size, 0),
                                   Image.eval(Image.merge("L", [img.split()[0]]), lambda v: 255 if v < 235 else 0))
            # bounding box of the strongly coloured square (ignores the soft shadow)
            r, g, b, _ = img.split()
            mask = Image.eval(g, lambda v: 255 if v < 150 else 0)
            box = mask.getbbox()
            if box:
                img = img.crop(box)
            w, h = img.size
            radius = int(min(w, h) * 0.17)
            alpha = Image.new("L", img.size, 0)
            ImageDraw.Draw(alpha).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
            img.putalpha(alpha)
            return img
    return None


def logo_png_bytes(size: int = 256) -> bytes | None:
    img = logo_image()
    if img is None:
        return None
    thumb = img.copy()
    thumb.thumbnail((size, size))
    buf = io.BytesIO()
    thumb.save(buf, "PNG")
    return buf.getvalue()


@functools.lru_cache(maxsize=4)
def logo_data_uri(size: int = 128) -> str:
    data = logo_png_bytes(size)
    return "data:image/png;base64," + base64.b64encode(data).decode() if data else ""
