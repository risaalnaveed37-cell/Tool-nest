"""Image tools: compress, resize, convert — written with Pillow.

The main goal is SHARP results (no blur):
  * resize with the LANCZOS filter (best quality),
  * add a light "unsharp mask" after shrinking,
  * when a target size is asked, keep quality high first and shrink the picture only a little if needed.
"""
import io

from PIL import Image, ImageFilter, ImageOps

try:
    from ..config import Config
except ImportError:
    from config import Config
from .errors import ApiError

Image.MAX_IMAGE_PIXELS = Config.MAX_IMAGE_PIXELS

# key -> (Pillow name, mime type, file extension)
FORMATS = {
    "jpeg": ("JPEG", "image/jpeg", "jpg"),
    "webp": ("WEBP", "image/webp", "webp"),
    "png": ("PNG", "image/png", "png"),
    "gif": ("GIF", "image/gif", "gif"),
    "bmp": ("BMP", "image/bmp", "bmp"),
    "tiff": ("TIFF", "image/tiff", "tiff"),
}


def open_image(data: bytes) -> Image.Image:
    """Open an uploaded image safely. Raises ApiError if it is not a real image."""
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Image.DecompressionBombError:
        raise ApiError("That image is too large (too many pixels).", 413)
    except Exception:
        raise ApiError("This file is not a valid image (JPG, PNG, WEBP, GIF, BMP, TIFF).")
    try:
        img = ImageOps.exif_transpose(img)       # fix photos that were taken sideways
    except Exception:
        pass
    return img


def has_alpha(img):
    return img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info)


def flatten(img, background=(255, 255, 255)):
    """Make a plain RGB image. Transparent areas are painted with `background`."""
    if has_alpha(img):
        rgba = img.convert("RGBA")
        base = Image.new("RGB", rgba.size, background)
        base.paste(rgba, mask=rgba.split()[3])
        return base
    return img.convert("RGB")


def _unsharp(img):
    flt = ImageFilter.UnsharpMask(radius=0.9, percent=65, threshold=2)
    if img.mode == "RGBA":
        r, g, b, a = img.split()
        rgb = Image.merge("RGB", (r, g, b)).filter(flt)
        return Image.merge("RGBA", (*rgb.split(), a))
    return img.filter(flt)


def resize_sharp(img, width, height, sharpen=True):
    """Resize with the best filter, then restore a little edge sharpness."""
    width, height = max(1, int(width)), max(1, int(height))
    if img.size == (width, height):
        return img
    if img.mode not in ("RGB", "RGBA", "L"):
        img = img.convert("RGBA" if has_alpha(img) else "RGB")
    out = img.resize((width, height), Image.Resampling.LANCZOS, reducing_gap=3.0)
    shrunk = width < img.width or height < img.height
    if sharpen and shrunk and min(width, height) >= 16:
        out = _unsharp(out)
    return out


def encode(img, fmt, quality=85):
    """Save an image to bytes in the requested format."""
    key = fmt.lower()
    if key not in FORMATS:
        raise ApiError("Unknown output format.")
    name = FORMATS[key][0]
    buf = io.BytesIO()
    if name == "JPEG":
        rgb = flatten(img)
        rgb.save(buf, "JPEG", quality=int(quality), optimize=True, progressive=True,
                 subsampling=0 if quality >= 92 else 2)
    elif name == "WEBP":
        out = img if img.mode in ("RGB", "RGBA") else img.convert("RGBA" if has_alpha(img) else "RGB")
        out.save(buf, "WEBP", quality=int(quality), method=4)
    elif name == "PNG":
        img.save(buf, "PNG", optimize=True)
    elif name == "GIF":
        img.convert("RGBA" if has_alpha(img) else "RGB").save(buf, "GIF")
    elif name == "BMP":
        flatten(img).save(buf, "BMP")
    elif name == "TIFF":
        img.save(buf, "TIFF", compression="tiff_lzw")
    return buf.getvalue()


# --------------------------------------------------------------------------- compress
def compress_to_target(img, limit_bytes, fmt="jpeg", start_width=None, sharpen=True):
    """Find the SHARPEST version that fits under `limit_bytes`.

    Order of tries: full size → a little smaller → smaller ... At each size we first try high quality,
    and only if that is too big we lower the quality (never below 50%) before shrinking further.
    """
    W = start_width or img.width
    H = round(img.height * W / img.width)
    base = resize_sharp(img, W, H, sharpen) if W != img.width else img
    for factor in (1, 0.9, 0.8, 0.7, 0.6, 0.5, 0.42, 0.35, 0.3, 0.25):
        w, h = max(40, round(W * factor)), max(40, round(H * factor))
        cand = base if factor == 1 else resize_sharp(base, w, h, sharpen)
        top = encode(cand, fmt, 92)
        if len(top) <= limit_bytes:
            return top, cand.width, cand.height, 92, False
        low = encode(cand, fmt, 50)
        if len(low) > limit_bytes:
            continue                         # even 50% is too big → shrink a little more
        lo, hi, best = 50, 92, low
        for _ in range(7):
            mid = (lo + hi) // 2
            if mid == lo:
                break
            data = encode(cand, fmt, mid)
            if len(data) <= limit_bytes:
                best, lo = data, mid
            else:
                hi = mid
        return best, cand.width, cand.height, lo, False
    w, h = max(40, round(W * 0.25)), max(40, round(H * 0.25))
    cand = resize_sharp(base, w, h, sharpen)
    return encode(cand, fmt, 30), cand.width, cand.height, 30, True


def compress(data, mode="target", target_kb=200, quality=85, fmt="jpeg", max_width=None, sharpen=True):
    """Returns (bytes, meta dict, mime, extension)."""
    if fmt not in ("jpeg", "webp"):
        raise ApiError("Compression output must be JPG or WEBP.")
    img = open_image(data)
    start_w = max_width if max_width and max_width < img.width else img.width
    meta = {"original_size": len(data), "kept_original": False, "missed_target": False}
    if mode == "quality":
        h = round(img.height * start_w / img.width)
        out_img = resize_sharp(img, start_w, h, sharpen) if start_w != img.width else img
        out = encode(out_img, fmt, quality)
        meta.update(width=out_img.width, height=out_img.height, quality=int(quality))
    else:
        limit = int(target_kb * 1024)
        if len(data) <= limit and start_w == img.width:
            meta.update(width=img.width, height=img.height, quality=100, kept_original=True)
            with Image.open(io.BytesIO(data)) as probe:
                real = (probe.format or "JPEG").lower()
            _, mime, ext = FORMATS.get(real, FORMATS["jpeg"])
            return data, meta, mime, ext
        out, w, h, q, miss = compress_to_target(img, limit, fmt, start_w, sharpen)
        meta.update(width=w, height=h, quality=q, missed_target=miss)
    meta["new_size"] = len(out)
    return out, meta, FORMATS[fmt][1], FORMATS[fmt][2]


# --------------------------------------------------------------------------- resize
def resize(data, width=None, height=None, mode="keep", fmt="jpeg", quality=92, sharpen=True):
    """mode: 'keep' (keep shape), 'stretch' (exact w×h), 'fill' (exact w×h, crop the edges)."""
    img = open_image(data)
    ow, oh = img.size
    if not width and not height:
        raise ApiError("Please give a width or a height.")
    if mode == "keep":
        if width and height:
            s = min(width / ow, height / oh)
            width, height = round(ow * s), round(oh * s)
        elif width:
            height = round(oh * width / ow)
        else:
            width = round(ow * height / oh)
    else:
        width = width or round(ow * height / oh)
        height = height or round(oh * width / ow)
    if width * height > 60_000_000:
        raise ApiError("That output size is too large.")
    if mode == "fill":
        out = ImageOps.fit(img.convert("RGBA" if has_alpha(img) else "RGB"), (width, height),
                           Image.Resampling.LANCZOS, centering=(0.5, 0.5))
        if sharpen and (width < ow or height < oh):
            out = _unsharp(out)
    else:
        out = resize_sharp(img, width, height, sharpen)
    return encode(out, fmt, quality), (out.width, out.height), FORMATS[fmt][1], FORMATS[fmt][2]


# --------------------------------------------------------------------------- convert
def convert(data, fmt="png", quality=92, background="#ffffff"):
    img = open_image(data)
    bg = tuple(int(background[i:i + 2], 16) for i in (1, 3, 5)) if background and len(background) == 7 else (255, 255, 255)
    if fmt in ("jpeg", "bmp"):
        img = flatten(img, bg)
    return encode(img, fmt, quality), (img.width, img.height), FORMATS[fmt][1], FORMATS[fmt][2]


def crop(data, x, y, w, h, shape="rect", fmt="png", quality=92, out_width=None):
    """Cut a rectangle (or circle) out of the picture. x, y, w, h are in pixels of the full-size photo."""
    from PIL import ImageDraw
    img = open_image(data)
    x, y, w, h = int(round(x)), int(round(y)), int(round(w)), int(round(h))
    x, y = max(0, min(x, img.width - 1)), max(0, min(y, img.height - 1))
    w, h = max(1, min(w, img.width - x)), max(1, min(h, img.height - y))
    if w < 2 or h < 2:
        raise ApiError("The selected area is too small.")
    out = img.crop((x, y, x + w, y + h))
    if out_width and 16 <= out_width != out.width:
        out = resize_sharp(out, out_width, max(1, round(out.height * out_width / out.width)))
    if shape == "circle":
        side = min(out.size)
        out = out.crop(((out.width - side) // 2, (out.height - side) // 2, (out.width + side) // 2, (out.height + side) // 2)).convert("RGBA")
        mask = Image.new("L", (side * 4, side * 4), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, side * 4 - 1, side * 4 - 1), fill=255)
        out.putalpha(mask.resize((side, side), Image.LANCZOS))
        fmt = "png" if fmt not in ("png", "webp") else fmt          # circles need transparency
    data_out = encode(out, fmt, quality)
    _, mime, ext = FORMATS[fmt]
    return data_out, out.size, mime, ext
