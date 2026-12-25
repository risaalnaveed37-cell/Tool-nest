"""QR code maker (PNG and SVG) using the `qrcode` package."""
import io
import re

import qrcode
from PIL import Image, ImageDraw
from qrcode.constants import ERROR_CORRECT_H, ERROR_CORRECT_L, ERROR_CORRECT_M, ERROR_CORRECT_Q

from .errors import ApiError
from . import images as img_service

EC = {"L": ERROR_CORRECT_L, "M": ERROR_CORRECT_M, "Q": ERROR_CORRECT_Q, "H": ERROR_CORRECT_H}
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def _check(data, fg, bg, size):
    if not data or not data.strip():
        raise ApiError("Please type something to put in the QR code.")
    if len(data) > 2000:
        raise ApiError("That text is too long for a QR code (limit 2000 characters).")
    if not HEX.match(fg or "") or not HEX.match(bg or ""):
        raise ApiError("Colours must look like #000000.")
    if not 128 <= size <= 2048:
        raise ApiError("Size must be between 128 and 2048 pixels.")


def _build(data, ec):
    qr = qrcode.QRCode(error_correction=EC.get(ec, ERROR_CORRECT_M), box_size=1, border=4)
    qr.add_data(data)
    try:
        qr.make(fit=True)
    except Exception:
        raise ApiError("That text is too long for a QR code.")
    return qr


def make_png(data, fg="#000000", bg="#ffffff", size=512, ec="M", logo=None):
    _check(data, fg, bg, size)
    if logo:
        ec = "H"                                   # a logo hides part of the code, so use the strongest repair level
    qr = _build(data, ec)
    n = qr.modules_count + 2 * qr.border
    qr.box_size = max(1, round(size / n))
    img = qr.make_image(fill_color=fg, back_color=bg).convert("RGB")
    if logo:
        logo_img = img_service.open_image(logo)
        logo_rgba = logo_img.convert("RGBA")
        box = int(img.width * 0.22)
        logo_rgba.thumbnail((box, box), Image.Resampling.LANCZOS)
        pad = max(4, box // 8)
        plate = Image.new("RGBA", (logo_rgba.width + 2 * pad, logo_rgba.height + 2 * pad), (0, 0, 0, 0))
        ImageDraw.Draw(plate).rounded_rectangle((0, 0, plate.width - 1, plate.height - 1), radius=pad, fill=bg)
        plate.alpha_composite(logo_rgba, (pad, pad))
        img.paste(plate, ((img.width - plate.width) // 2, (img.height - plate.height) // 2), plate)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def make_svg(data, fg="#000000", bg="#ffffff", size=512, ec="M"):
    """Sharp at any size — best for printing."""
    _check(data, fg, bg, size)
    qr = _build(data, ec)
    matrix = qr.get_matrix()                       # includes the quiet border
    n = len(matrix)
    path = []
    for y, row in enumerate(matrix):
        x = 0
        while x < n:                               # join neighbouring dark squares into one stroke
            if row[x]:
                start = x
                while x < n and row[x]:
                    x += 1
                path.append(f"M{start} {y}h{x - start}v1h-{x - start}z")
            else:
                x += 1
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" width="{size}" height="{size}" '
            f'shape-rendering="crispEdges"><rect width="{n}" height="{n}" fill="{bg}"/>'
            f'<path d="{"".join(path)}" fill="{fg}"/></svg>').encode("utf-8")
