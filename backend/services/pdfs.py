"""PDF tools: merge, split, images → PDF (pypdf + img2pdf)."""
import io
import re
import zipfile

import img2pdf
from pypdf import PdfReader, PdfWriter
from pypdf.errors import PdfReadError

try:
    from ..config import Config
except ImportError:
    from config import Config
from .errors import ApiError
from . import images as img_service


def _reader(data: bytes) -> PdfReader:
    if not data.lstrip()[:5].startswith(b"%PDF"):
        raise ApiError("This file is not a PDF.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            try:
                ok = reader.decrypt("")
            except Exception:
                ok = 0
            if not ok:
                raise ApiError("This PDF is password-protected. Please remove the password first.")
        n = len(reader.pages)
    except ApiError:
        raise
    except (PdfReadError, Exception):
        raise ApiError("This PDF could not be read. It may be damaged.")
    if n > Config.MAX_PDF_PAGES:
        raise ApiError(f"That PDF has too many pages (limit {Config.MAX_PDF_PAGES}).")
    return reader


def page_count(data: bytes) -> int:
    return len(_reader(data).pages)


def merge(blobs):
    if len(blobs) < 2:
        raise ApiError("Please choose at least 2 PDF files to merge.")
    writer = PdfWriter()
    total = 0
    for blob in blobs:
        reader = _reader(blob)
        total += len(reader.pages)
        if total > Config.MAX_PDF_PAGES:
            raise ApiError(f"Too many pages in total (limit {Config.MAX_PDF_PAGES}).")
        for page in reader.pages:
            writer.add_page(page)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue(), total


def parse_ranges(text, total):
    """'1-3, 5, 8-10'  ->  [0, 1, 2, 4, 7, 8, 9]  (0-based page numbers)."""
    out = []
    for part in (text or "").split(","):
        part = part.strip()
        if not part:
            continue
        m = re.fullmatch(r"(\d+)\s*(?:-\s*(\d+))?", part)
        if not m:
            raise ApiError(f'"{part}" is not a valid page range.')
        a = int(m.group(1))
        b = int(m.group(2)) if m.group(2) else a
        if a > b:
            a, b = b, a
        if a < 1 or b > total:
            raise ApiError(f"Pages must be between 1 and {total}.")
        out.extend(range(a - 1, b))
    if not out:
        raise ApiError("Please type the pages you want, for example 1-3, 5.")
    return out


def _write_pages(reader, indices):
    writer = PdfWriter()
    for i in indices:
        writer.add_page(reader.pages[i])
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def extract(data, ranges_text):
    reader = _reader(data)
    idx = parse_ranges(ranges_text, len(reader.pages))
    return _write_pages(reader, idx), len(idx)


def split_into_zip(data, every=1):
    """One PDF per `every` pages, all inside a ZIP file."""
    reader = _reader(data)
    total = len(reader.pages)
    every = max(1, every)
    parts = [list(range(i, min(i + every, total))) for i in range(0, total, every)]
    if len(parts) > 400:
        raise ApiError("That would make too many files. Choose a bigger number of pages per file.")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for part in parts:
            label = f"page-{part[0] + 1}" if len(part) == 1 else f"pages-{part[0] + 1}-{part[-1] + 1}"
            z.writestr(f"{label}.pdf", _write_pages(reader, part))
    return buf.getvalue(), len(parts)


# --------------------------------------------------------------------------- images -> pdf
PAGE_SIZES_MM = {"a4": (210.0, 297.0), "letter": (215.9, 279.4)}


def images_to_pdf(blobs, size="a4", orientation="auto", margin_mm=10):
    """Each image becomes one page. Photos keep their quality (they are not shrunk)."""
    if not blobs:
        raise ApiError("Please choose at least one image.")
    writer = PdfWriter()
    for data in blobs:
        img = img_service.open_image(data)
        rgb = img_service.flatten(img)
        buf = io.BytesIO()
        rgb.save(buf, "JPEG", quality=95, subsampling=0, optimize=True)
        jpg = buf.getvalue()
        w, h = rgb.size
        if size == "fit":
            layout = img2pdf.get_layout_fun(None, None, None, None)      # page = image size
            page_pdf = img2pdf.convert(jpg, layout_fun=layout)
        else:
            pw, ph = PAGE_SIZES_MM.get(size, PAGE_SIZES_MM["a4"])
            landscape = (w > h) if orientation == "auto" else orientation == "landscape"
            if landscape:
                pw, ph = ph, pw
            layout = img2pdf.get_layout_fun(
                (img2pdf.mm_to_pt(pw), img2pdf.mm_to_pt(ph)),
                border=(img2pdf.mm_to_pt(margin_mm), img2pdf.mm_to_pt(margin_mm)),
                fit=img2pdf.FitMode.into,
            )
            page_pdf = img2pdf.convert(jpg, layout_fun=layout)
        reader = PdfReader(io.BytesIO(page_pdf))
        writer.add_page(reader.pages[0])
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
