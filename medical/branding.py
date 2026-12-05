"""
Nidaan brand: name, tagline, colours and logo files.

The logo pieces are cut out of the brand board PNGs in the project folder
(Pillow + NumPy) and saved in assets/. Run once:  .venv/bin/python -m medical.branding
The app also builds them automatically if they are missing.
"""

import os

import numpy as np
from PIL import Image, ImageDraw

from medical.utils import BASE_DIR

NAME = "Nidaan"
NAME_HINDI = "निदान"
TAGLINE = "Care that feels like family"
MOTTO = "Seva · Sneh · Swasthya"

# Brand colours (from the brand board)
KUMKUM = "#7A1F3D"
SAFFRON = "#E8772E"
MARIGOLD = "#F5B323"
TEMPLE_GOLD = "#C9A15A"
IVORY = "#FBF6EE"
INK = "#2B1A1F"

THEMES = {
    "light": {"primaryColor": KUMKUM, "backgroundColor": IVORY,
              "secondaryBackgroundColor": "#F3E7D8", "textColor": INK},
    "dark": {"primaryColor": SAFFRON, "backgroundColor": "#1C1115",
             "secondaryBackgroundColor": "#2C1B21", "textColor": "#F5EDE3"},
}

ASSETS = os.path.join(BASE_DIR, "assets")
SOURCE_LOGO = os.path.join(BASE_DIR, "Primary logo — Namaste Heart.png")
SOURCE_USE = os.path.join(BASE_DIR, "Brand in use.png")

MARK = os.path.join(ASSETS, "logo_mark.png")              # palms + heart only
APP_ICON = os.path.join(ASSETS, "app_icon.png")           # rounded kumkum square
FULL = {"light": os.path.join(ASSETS, "logo_full.png"),   # mark + name + tagline
        "dark": os.path.join(ASSETS, "logo_full_dark.png")}
WIDE = {"light": os.path.join(ASSETS, "logo_wide.png"),   # mark + name side by side
        "dark": os.path.join(ASSETS, "logo_wide_dark.png")}

# Areas (left, top, right, bottom) inside the 2400 x 1600 primary logo board
_MARK_BOX = (490, 390, 790, 820)
_FULL_BOX = (230, 370, 1045, 1240)
_WORD_BOX = (400, 890, 890, 1035)
# Area of the app icon inside "Brand in use.png"
_ICON_BOX = (276, 289, 468, 481)


# ---------------------------------------------------------------------
#  Image helpers (NumPy arrays)
# ---------------------------------------------------------------------
def _remove_background(img, bg=(255, 253, 248)):
    """Make the ivory paper transparent, keeping soft (anti-aliased) edges."""
    a = np.asarray(img.convert("RGB"), dtype=float)
    bg = np.array(bg, dtype=float)
    # how far each channel is from the paper colour, as a share of the way to 0 / 255
    room = np.where(a < bg, bg, 255 - bg)
    room[room == 0] = 1
    distance = (np.abs(a - bg) / room).max(axis=2)
    # anything clearly different from the paper is fully solid; only edges fade
    alpha = np.clip(distance / 0.25, 0, 1)
    safe = np.where(alpha == 0, 1, alpha)[..., None]
    rgb = np.clip((a - bg * (1 - safe)) / safe, 0, 255)
    out = np.dstack([rgb, alpha * 255]).astype(np.uint8)
    return _trim(Image.fromarray(out))


def _trim(img, pad=6):
    """Cut away empty transparent border."""
    left, top, right, bottom = img.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    return img.crop((max(left - pad, 0), max(top - pad, 0),
                     min(right + pad, img.width), min(bottom + pad, img.height)))


def _light_text(img):
    """Dark-mode copy: turn the dark grey/brown lettering ivory so it shows on dark."""
    a = np.array(img)
    rgb = a[..., :3].astype(int)
    chroma = rgb.max(axis=2) - rgb.min(axis=2)
    text = (chroma < 70) & (rgb.max(axis=2) < 160)
    a[text, 0], a[text, 1], a[text, 2] = 245, 237, 227
    return Image.fromarray(a)


def _side_by_side(mark, word, gap=0.18):
    """Mark on the left, name on the right, centred vertically."""
    height = mark.height
    word = word.resize((int(word.width * height * 0.5 / word.height), int(height * 0.5)),
                       Image.LANCZOS)
    space = int(height * gap)
    canvas = Image.new("RGBA", (mark.width + space + word.width, height), (0, 0, 0, 0))
    canvas.paste(mark, (0, 0), mark)
    canvas.paste(word, (mark.width + space, (height - word.height) // 2), word)
    return canvas


def _rounded_icon(img, radius_ratio=0.22):
    img = img.convert("RGBA")
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, img.width - 1, img.height - 1),
                                           radius=int(img.width * radius_ratio), fill=255)
    img.putalpha(mask)
    return img


# ---------------------------------------------------------------------
#  Build / use
# ---------------------------------------------------------------------
def all_assets():
    return [MARK, APP_ICON, *FULL.values(), *WIDE.values()]


def build_assets(force=False):
    """Create the logo files in assets/. Returns True if they are ready."""
    if not force and all(os.path.isfile(p) for p in all_assets()):
        return True
    if not (os.path.isfile(SOURCE_LOGO) and os.path.isfile(SOURCE_USE)):
        return False
    os.makedirs(ASSETS, exist_ok=True)
    board = Image.open(SOURCE_LOGO)

    mark = _remove_background(board.crop(_MARK_BOX))
    mark.save(MARK)

    full = _remove_background(board.crop(_FULL_BOX))
    full.save(FULL["light"])
    _light_text(full).save(FULL["dark"])

    word = _remove_background(board.crop(_WORD_BOX))
    small_mark = mark.resize((int(mark.width * 0.6), int(mark.height * 0.6)), Image.LANCZOS)
    wide = _side_by_side(small_mark, word)
    wide.save(WIDE["light"])
    _light_text(wide).save(WIDE["dark"])

    icon = Image.open(SOURCE_USE).crop(_ICON_BOX).resize((256, 256), Image.LANCZOS)
    _rounded_icon(icon).save(APP_ICON)
    return True


def asset(path):
    """Path if the file exists, else None (so the app still runs without logos)."""
    return path if os.path.isfile(path) else None


def mode(dark):
    return "dark" if dark else "light"


if __name__ == "__main__":
    ok = build_assets(force=True)
    print("Logo files created in assets/" if ok else "Brand PNG files not found.")
