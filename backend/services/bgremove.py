"""Background remover using the free `rembg` library (U2-Net small model)."""
import io
import threading

from PIL import Image

from .errors import ApiError
from . import images as imgs

_session = None
_lock = threading.Lock()


def _get_session():
    global _session
    with _lock:
        if _session is None:
            try:
                from rembg import new_session
                _session = new_session("u2netp")      # small model (~4 MB), downloads once on first use
            except ImportError:
                raise ApiError("Background remover is not installed on this server.", 503)
            except Exception as e:       # noqa: BLE001
                import traceback
                traceback.print_exc()
                raise ApiError("The AI model could not be loaded (" + type(e).__name__ + "). It needs internet "
                               "the first time.", 503)
        return _session


def remove(data, max_side=1600):
    img = imgs.open_image(data).convert("RGBA")
    if max(img.size) > max_side:
        r = max_side / max(img.size)
        img = img.resize((round(img.width * r), round(img.height * r)), Image.LANCZOS)
    from rembg import remove as rb_remove
    out = rb_remove(img, session=_get_session())
    buf = io.BytesIO()
    out.save(buf, "PNG", optimize=True)
    return buf.getvalue(), out.size


def remove_simple(data, tolerance=40, max_side=1600):
    """Works without AI or internet: removes a plain background (white wall, studio backdrop, sky).
    It finds the background colour from the photo's edges and erases every similar area connected to the edges."""
    import numpy as np
    from PIL import ImageDraw, ImageFilter
    img = imgs.open_image(data).convert("RGBA")
    if max(img.size) > max_side:
        r = max_side / max(img.size)
        img = img.resize((round(img.width * r), round(img.height * r)), Image.LANCZOS)
    rgb = np.asarray(img.convert("RGB")).astype(np.int16)
    h, w = rgb.shape[:2]
    edge = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    bg = np.median(edge, axis=0)
    dist = np.sqrt(((rgb - bg) ** 2).sum(axis=2))
    same = (dist <= tolerance).astype(np.uint8) * 255        # 255 = looks like background
    mask = Image.fromarray(same, "L")
    seeds = [(x, y) for x in range(0, w, max(1, w // 40)) for y in (0, h - 1)] + \
            [(x, y) for y in range(0, h, max(1, h // 40)) for x in (0, w - 1)]
    flood = Image.new("L", (w, h), 0)
    work = mask.copy()
    for sx, sy in seeds:
        if work.getpixel((sx, sy)) == 255:
            ImageDraw.floodfill(work, (sx, sy), 128, thresh=0)
    bgmask = work.point(lambda v: 255 if v == 128 else 0)
    alpha = bgmask.point(lambda v: 255 - v).filter(ImageFilter.GaussianBlur(1.2))
    img.putalpha(alpha)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue(), img.size


def remove_grabcut(data, max_side=1000, iterations=5):
    """Offline method for busy backgrounds (needs `pip install opencv-python-headless`).
    Assumes the subject (person / object) is roughly in the middle; the outer edge is treated as background."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        raise ApiError("GrabCut needs opencv-python-headless.", 503)
    img = imgs.open_image(data).convert("RGBA")
    if max(img.size) > max_side:
        r = max_side / max(img.size)
        img = img.resize((round(img.width * r), round(img.height * r)), Image.LANCZOS)
    bgr = cv2.cvtColor(np.asarray(img.convert("RGB")), cv2.COLOR_RGB2BGR)
    h, w = bgr.shape[:2]
    mask = np.full((h, w), cv2.GC_PR_BGD, np.uint8)
    mx, my = int(w * 0.06), int(h * 0.04)
    mask[my:h - my, mx:w - mx] = cv2.GC_PR_FGD
    mask[int(h * 0.25):int(h * 0.9), int(w * 0.3):int(w * 0.7)] = cv2.GC_FGD       # sure subject: the middle
    mask[:max(2, h // 60), :] = cv2.GC_BGD
    mask[:, :max(2, w // 60)] = cv2.GC_BGD
    mask[:, w - max(2, w // 60):] = cv2.GC_BGD
    bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    cv2.grabCut(bgr, mask, None, bgd, fgd, iterations, cv2.GC_INIT_WITH_MASK)
    fg = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    fg = cv2.GaussianBlur(fg, (0, 0), 1.5)
    img.putalpha(Image.fromarray(fg, "L"))
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue(), img.size


def transparent_share(png_bytes):
    a = Image.open(io.BytesIO(png_bytes)).getchannel("A")
    hist = a.histogram()
    return sum(hist[:40]) / max(1, a.width * a.height)
