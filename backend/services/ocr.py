"""Text extraction (OCR) from images and videos using Tesseract."""
import base64
import io
import os
import re
import subprocess
from functools import lru_cache

from PIL import Image, ImageOps, ImageStat

from .errors import ApiError
from . import images as imgs
from . import video as vid

try:
    import pytesseract
except ImportError:         # pragma: no cover
    pytesseract = None

LANG_NAMES = {"eng": "English", "urd": "Urdu", "ara": "Arabic", "hin": "Hindi", "fra": "French", "deu": "German",
              "spa": "Spanish", "ita": "Italian", "por": "Portuguese", "rus": "Russian", "tur": "Turkish",
              "chi_sim": "Chinese (Simplified)", "chi_tra": "Chinese (Traditional)", "jpn": "Japanese",
              "kor": "Korean", "ind": "Indonesian", "nld": "Dutch", "pol": "Polish", "tha": "Thai", "vie": "Vietnamese",
              "heb": "Hebrew", "ben": "Bengali", "pan": "Punjabi", "fas": "Persian"}


@lru_cache(maxsize=1)
def available_languages():
    if pytesseract is None:
        return []
    try:
        langs = [l for l in pytesseract.get_languages(config="") if l not in ("osd", "equ")]
    except Exception:       # noqa: BLE001
        return []
    return [{"code": c, "name": LANG_NAMES.get(c, c)} for c in sorted(langs, key=lambda x: (x != "eng", x))]


def _check(lang):
    if pytesseract is None or not available_languages():
        raise ApiError("Text reading is not available on this server (Tesseract is not installed).", 503)
    codes = {l["code"] for l in available_languages()}
    parts = [p for p in re.split(r"[+]", lang or "eng") if p]
    if not parts or any(p not in codes for p in parts) or len(parts) > 3:
        raise ApiError("This language is not installed on the server.")
    return "+".join(parts)


def prepare(img):
    """Make the picture easier to read: bigger, grey, high contrast, dark-on-light."""
    g = ImageOps.grayscale(img.convert("RGB"))
    scale = 1.0
    long_side = max(g.size)
    if long_side < 1500:
        scale = min(3.0, 1500 / long_side)
        g = g.resize((round(g.width * scale), round(g.height * scale)), Image.LANCZOS)
    g = ImageOps.autocontrast(g, cutoff=2)
    if ImageStat.Stat(g).mean[0] < 110:
        g = ImageOps.invert(g)
    return g, scale


def read_image(img, lang="eng", with_boxes=True):
    """Returns dict(text, confidence, words=[{t,x,y,w,h}] in original pixel coordinates)."""
    lang = _check(lang)
    g, scale = prepare(img)
    cfg = "--psm 3"
    try:
        text = pytesseract.image_to_string(g, lang=lang, config=cfg, timeout=90)
        words, confs = [], []
        if with_boxes:
            d = pytesseract.image_to_data(g, lang=lang, config=cfg, output_type=pytesseract.Output.DICT, timeout=90)
            for i, t in enumerate(d["text"]):
                try:
                    c = float(d["conf"][i])
                except ValueError:
                    continue
                if t.strip() and c > 0:
                    confs.append(c)
                if t.strip() and c > 55:
                    words.append({"t": t, "x": round(d["left"][i] / scale), "y": round(d["top"][i] / scale),
                                  "w": round(d["width"][i] / scale), "h": round(d["height"][i] / scale)})
    except RuntimeError:
        raise ApiError("Reading this picture took too long. Try a smaller image.")
    text = "\n".join(line.rstrip() for line in text.splitlines()).strip()
    return {"text": text, "confidence": round(sum(confs) / len(confs)) if confs else 0, "words": words}


def read_image_bytes(data, lang="eng"):
    img = imgs.open_image(data)
    res = read_image(img, lang)
    res["width"], res["height"] = img.size
    return res


def _words(text):
    return set(re.findall(r"\w+", text.lower()))


def _similar(a, b):
    if not a or not b:
        return False
    return 2 * len(a & b) / (len(a) + len(b)) > 0.85


def video_job(job, src, out_dir, lang="eng", every=2.0, max_frames=150):
    """Takes a picture every `every` seconds, reads each one, and skips repeated text."""
    _check(lang)
    info = vid.probe(src)
    every = max(0.5, float(every))
    count = int(min(max_frames, max(1, info["duration"] // every + 1)))
    frames_dir = os.path.join(out_dir, "frames")
    os.makedirs(frames_dir, exist_ok=True)
    job.update(2, "Picking frames from the video…")
    cmd = [vid.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y", "-i", src,
           "-vf", f"fps=1/{every},scale='min(1280,iw)':-2", "-frames:v", str(count), "-q:v", "3",
           os.path.join(frames_dir, "f%04d.jpg")]
    p = subprocess.run(cmd, capture_output=True, timeout=600)
    files = sorted(f for f in os.listdir(frames_dir) if f.endswith(".jpg"))
    if p.returncode != 0 or not files:
        raise ApiError("Could not read pictures from this video.")
    job.result = {"partial": True, "items": [], "frames": len(files)}
    items, last = [], set()
    for i, name in enumerate(files):
        if job.cancel_flag.is_set():
            return
        job.update(5 + 94 * i / len(files), f"Reading frame {i + 1} of {len(files)}…")
        with Image.open(os.path.join(frames_dir, name)) as im:
            im.load()
            res = read_image(im, lang, with_boxes=False)
            words = _words(res["text"])
            if len(res["text"]) < 3 or _similar(words, last):
                continue
            last = words
            thumb = im.convert("RGB")
            thumb.thumbnail((360, 360))
            buf = io.BytesIO()
            thumb.save(buf, "JPEG", quality=70)
        items.append({"time": round(i * every, 1), "text": res["text"], "confidence": res["confidence"],
                      "thumb": "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()})
        job.result = {"partial": True, "items": list(items), "frames": len(files)}
    job.result = {"items": items, "frames": len(files), "duration": round(info["duration"], 1),
                  "text": "\n\n".join(it["text"] for it in items)}
