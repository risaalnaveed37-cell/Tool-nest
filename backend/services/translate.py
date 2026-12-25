"""Language translator using the free MyMemory web service (no key needed)."""
import re
from functools import lru_cache

import requests

from .errors import ApiError

LANGS = {
    "en": "English", "ur": "Urdu", "ar": "Arabic", "hi": "Hindi", "pa": "Punjabi", "fa": "Persian", "bn": "Bengali",
    "fr": "French", "de": "German", "es": "Spanish", "it": "Italian", "pt": "Portuguese", "ru": "Russian",
    "tr": "Turkish", "zh-CN": "Chinese (Simplified)", "ja": "Japanese", "ko": "Korean", "id": "Indonesian",
    "nl": "Dutch", "sv": "Swedish", "pl": "Polish", "ps": "Pashto", "sd": "Sindhi",
}
API = "https://api.mymemory.translated.net/get"
MAX_CHARS = 5000
CHUNK = 450          # the free service accepts about 500 characters per request


def chunks(text):
    """Cut the text at sentence/line ends so every piece is short enough."""
    pieces = re.split(r"(?<=[.!?۔؟\n])", text)
    out, cur = [], ""
    for p in pieces:
        if len(cur) + len(p) > CHUNK and cur:
            out.append(cur)
            cur = ""
        while len(p) > CHUNK:
            out.append(p[:CHUNK])
            p = p[CHUNK:]
        cur += p
    if cur:
        out.append(cur)
    return [c for c in out if c.strip()]


@lru_cache(maxsize=512)
def _translate_chunk(text, src, dst):
    try:
        r = requests.get(API, params={"q": text, "langpair": f"{src}|{dst}"}, timeout=12)
        data = r.json()
    except requests.RequestException:
        raise ApiError("The translation service could not be reached. Please try again.", 502)
    except ValueError:
        raise ApiError("The translation service sent an unexpected answer.", 502)
    out = (data.get("responseData") or {}).get("translatedText") or ""
    if "MYMEMORY WARNING" in out.upper() or str(data.get("responseStatus")) == "429":
        raise ApiError("The free daily translation limit was reached. Please try again tomorrow.", 429)
    if str(data.get("responseStatus")) not in ("200", "None") or not out:
        raise ApiError("The text could not be translated.", 502)
    return out


def translate(text, src, dst):
    text = (text or "").strip()
    if not text:
        raise ApiError("Please type some text to translate.")
    if len(text) > MAX_CHARS:
        raise ApiError(f"Please use at most {MAX_CHARS} characters.")
    if dst not in LANGS or (src != "Autodetect" and src not in LANGS):
        raise ApiError("Unknown language.")
    if src == dst:
        return text
    import html
    parts = [html.unescape(_translate_chunk(c, src, dst)) for c in chunks(text)]
    return re.sub(r" ?\n ?", "\n", " ".join(parts))
