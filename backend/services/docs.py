"""PDF -> Word (.docx) using pdf2docx (keeps text, tables, pictures and layout as well as possible)."""
import os
import tempfile
import warnings

try:
    from ..config import Config
except ImportError:
    from config import Config
from .errors import ApiError
from . import pdfs

MAX_PAGES = 300


def pdf_to_docx(data):
    reader = pdfs._reader(data)
    n = len(reader.pages)
    if n > MAX_PAGES:
        raise ApiError(f"This PDF has {n} pages. Word conversion supports up to {MAX_PAGES} pages.", 413)
    chars = 0
    for page in reader.pages[:5]:
        try:
            chars += len((page.extract_text() or "").strip())
        except Exception:       # noqa: BLE001
            pass
    if chars < 15:
        raise ApiError("This PDF looks like scanned pictures (no real text inside). Use the Text Extractor (OCR) tool "
                       "to read it, then paste the text into Word.")
    try:
        from pdf2docx import Converter
    except ImportError:
        raise ApiError("PDF to Word is not installed on this server (pip install pdf2docx).", 503)
    os.makedirs(Config.TMP_DIR, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=Config.TMP_DIR) as d:
        src, out = os.path.join(d, "in.pdf"), os.path.join(d, "out.docx")
        with open(src, "wb") as f:
            f.write(data)
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                cv = Converter(src)
                try:
                    cv.convert(out, start=0, end=None)
                finally:
                    cv.close()
        except Exception:       # noqa: BLE001
            raise ApiError("This PDF could not be converted. It may be damaged or protected.")
        if not os.path.exists(out) or os.path.getsize(out) == 0:
            raise ApiError("The conversion produced no document.")
        with open(out, "rb") as f:
            return f.read(), n
