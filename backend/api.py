"""All /api/... routes. Every route returns either a file or JSON. Errors are always JSON: {"error": "..."}"""
import io
import json
import os
import time
import zipfile
from collections import defaultdict, deque
from threading import Lock
from urllib.parse import quote

from flask import Blueprint, Response, jsonify, request, send_file

try:
    from .config import Config
    from .services import files as F
    from .services import images, pdfs, qr, translate, ocr, video, bgremove, docs
    from .services.errors import ApiError
    from .services.jobs import manager
except ImportError:
    from config import Config
    from services import files as F
    from services import images, pdfs, qr, translate, ocr, video, bgremove, docs
    from services.errors import ApiError
    from services.jobs import manager

bp = Blueprint("api", __name__, url_prefix="/api")

# ---------------------------------------------------------------- rate limit
_hits = defaultdict(deque)
_hits_lock = Lock()


@bp.before_request
def rate_limit():
    ip = request.remote_addr or "?"
    now = time.time()
    with _hits_lock:
        q = _hits[ip]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= Config.RATE_LIMIT_PER_MIN:
            raise ApiError("Too many requests. Please wait a minute and try again.", 429)
        q.append(now)
        if len(_hits) > 5000:           # forget old visitors so memory never grows forever
            for k in [k for k, v in _hits.items() if not v or now - v[-1] > 60]:
                _hits.pop(k, None)


@bp.errorhandler(ApiError)
def api_error(e):
    return jsonify(error=e.message), e.status


def file_response(data, mime, filename, meta=None):
    resp = Response(data, mimetype=mime)
    resp.headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(filename)}"
    resp.headers["Cache-Control"] = "no-store"
    if meta is not None:
        resp.headers["X-ToolNest-Meta"] = quote(json.dumps(meta))
        resp.headers["Access-Control-Expose-Headers"] = "X-ToolNest-Meta, Content-Disposition"
    return resp


def one_image():
    f = request.files.get("file")
    return F.read_upload(f, Config.MAX_IMAGE_BYTES, "image"), f.filename


# ---------------------------------------------------------------- health
@bp.get("/health")
def health():
    langs = ocr.available_languages()
    try:
        video.ffmpeg_path()
        ffmpeg = True
    except ApiError:
        ffmpeg = False
    try:
        import rembg  # noqa: F401
        rembg_ok = True
    except Exception:       # noqa: BLE001
        rembg_ok = False
    return jsonify(ok=True, ocr=bool(langs), ocr_languages=langs, ffmpeg=ffmpeg, background_remover=rembg_ok,
                   limits={"image_mb": Config.MAX_IMAGE_BYTES >> 20, "pdf_mb": Config.MAX_PDF_BYTES >> 20,
                           "video_mb": Config.MAX_VIDEO_BYTES >> 20})


# ---------------------------------------------------------------- images
@bp.post("/image/compress")
def image_compress():
    data, name = one_image()
    fmt = request.form.get("format", "jpeg")
    out, meta, mime, ext = images.compress(
        data,
        mode=request.form.get("mode", "target"),
        target_kb=F.to_float(request.form.get("target_kb"), 200, 5, 20000, "target size"),
        quality=F.to_int(request.form.get("quality"), 85, 30, 100, "quality"),
        fmt=fmt if fmt in ("jpeg", "webp") else "jpeg",
        max_width=F.to_int(request.form.get("max_width"), None, 50, 20000, "max width"),
        sharpen=F.to_bool(request.form.get("sharpen"), True))
    suffix = "" if meta.get("kept_original") else "-compressed"
    return file_response(out, mime, F.base_name(name) + suffix + "." + ext, meta)


@bp.post("/image/resize")
def image_resize():
    data, name = one_image()
    fmt = request.form.get("format", "jpeg")
    out, (w, h), mime, ext = images.resize(
        data,
        width=F.to_int(request.form.get("width"), None, 1, 12000, "width"),
        height=F.to_int(request.form.get("height"), None, 1, 12000, "height"),
        mode=request.form.get("mode", "keep"),
        fmt=fmt if fmt in images.FORMATS else "jpeg",
        quality=F.to_int(request.form.get("quality"), 92, 30, 100, "quality"),
        sharpen=F.to_bool(request.form.get("sharpen"), True))
    return file_response(out, mime, f"{F.base_name(name)}-{w}x{h}.{ext}", {"width": w, "height": h, "size": len(out)})


@bp.post("/image/convert")
def image_convert():
    data, name = one_image()
    fmt = request.form.get("format", "png")
    if fmt not in images.FORMATS:
        raise ApiError("Unknown output format.")
    out, size, mime, ext = images.convert(
        data, fmt, quality=F.to_int(request.form.get("quality"), 92, 30, 100, "quality"),
        background=request.form.get("background", "#ffffff"))
    return file_response(out, mime, F.base_name(name) + "." + ext, {"width": size[0], "height": size[1], "size": len(out)})


@bp.post("/image/crop")
def image_crop():
    data, name = one_image()
    fmt = request.form.get("format", "png")
    out, (w, h), mime, ext = images.crop(
        data,
        x=F.to_float(request.form.get("x"), 0, 0, 100000, "x"), y=F.to_float(request.form.get("y"), 0, 0, 100000, "y"),
        w=F.to_float(request.form.get("w"), 1, 1, 100000, "width"), h=F.to_float(request.form.get("h"), 1, 1, 100000, "height"),
        shape="circle" if request.form.get("shape") == "circle" else "rect",
        fmt=fmt if fmt in ("png", "jpeg", "webp") else "png",
        quality=F.to_int(request.form.get("quality"), 92, 30, 100, "quality"),
        out_width=F.to_int(request.form.get("out_width"), None, 16, 8000, "output width"))
    return file_response(out, mime, f"{F.base_name(name)}-cropped.{ext}", {"width": w, "height": h, "size": len(out)})


@bp.post("/image/ocr")
def image_ocr():
    data, _ = one_image()
    return jsonify(ocr.read_image_bytes(data, request.form.get("lang", "eng")))


@bp.get("/ocr/languages")
def ocr_languages():
    return jsonify(languages=ocr.available_languages())


@bp.post("/bg/remove")
def bg_remove():
    """mode: auto (AI -> GrabCut -> plain background) | ai | grabcut | simple"""
    data, name = one_image()
    mode = request.form.get("mode", "auto")
    tol = F.to_int(request.form.get("tolerance"), 40, 5, 150, "tolerance")
    note = ""

    def run(method):
        if method == "ai": return bgremove.remove(data)
        if method == "grabcut": return bgremove.remove_grabcut(data)
        return bgremove.remove_simple(data, tol)

    order = {"auto": ["ai", "grabcut", "simple"], "ai": ["ai"], "grabcut": ["grabcut"], "simple": ["simple"]}.get(mode, ["ai"])
    method, out, size = None, None, None
    for m in order:
        try:
            out, size = run(m); method = m
            if m == "simple" and mode == "auto" and bgremove.transparent_share(out) < 0.03:
                note = "Nothing could be separated: this photo's background is not plain."
            break
        except ApiError as e:
            if e.status != 503 or m == order[-1]:
                raise
            note = note or e.message
    return file_response(out, "image/png", F.base_name(name) + "-no-bg.png",
                         {"width": size[0], "height": size[1], "method": method, "note": note,
                          "removed": round(bgremove.transparent_share(out), 3)})


# ---------------------------------------------------------------- pdf
def pdf_blobs(min_files=1):
    files = F.get_files(request, "files", 40)
    if len(files) < min_files:
        raise ApiError(f"Please choose at least {min_files} files.")
    return [F.read_upload(f, Config.MAX_PDF_BYTES, "PDF") for f in files]


@bp.post("/pdf/merge")
def pdf_merge():
    out, pages = pdfs.merge(pdf_blobs(2))
    return file_response(out, "application/pdf", "merged.pdf", {"pages": pages, "size": len(out)})


@bp.post("/pdf/to-word")
def pdf_to_word():
    f = request.files.get("file")
    data = F.read_upload(f, Config.MAX_PDF_BYTES, "PDF")
    out, pages = docs.pdf_to_docx(data)
    return file_response(out, "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                         F.base_name(f.filename) + ".docx", {"pages": pages, "size": len(out)})


@bp.post("/pdf/info")
def pdf_info():
    data = F.read_upload(request.files.get("file"), Config.MAX_PDF_BYTES, "PDF")
    return jsonify(pages=pdfs.page_count(data), size=len(data))


@bp.post("/pdf/split")
def pdf_split():
    f = request.files.get("file")
    data = F.read_upload(f, Config.MAX_PDF_BYTES, "PDF")
    base = F.base_name(f.filename)
    if request.form.get("mode", "extract") == "every":
        n = F.to_int(request.form.get("every"), 1, 1, 2000, "pages per file")
        out, parts = pdfs.split_into_zip(data, n)
        return file_response(out, "application/zip", base + "-split.zip", {"parts": parts})
    out, pages = pdfs.extract(data, request.form.get("ranges", ""))
    return file_response(out, "application/pdf", base + "-pages.pdf", {"pages": pages})


@bp.post("/pdf/from-images")
def pdf_from_images():
    files = F.get_files(request, "files", 40)
    blobs = [F.read_upload(f, Config.MAX_IMAGE_BYTES, "image") for f in files]
    size = request.form.get("size", "a4")
    orient = request.form.get("orientation", "auto")
    out = pdfs.images_to_pdf(blobs, size if size in ("a4", "letter", "fit") else "a4",
                             orient if orient in ("auto", "portrait", "landscape") else "auto",
                             F.to_float(request.form.get("margin"), 10, 0, 50, "margin"))
    return file_response(out, "application/pdf", "images.pdf", {"pages": len(blobs), "size": len(out)})


# ---------------------------------------------------------------- QR / translate
@bp.post("/qr")
def qr_make():
    j = request.get_json(silent=True) if request.is_json else None
    form = j if j is not None else request.form
    text = (form.get("text") or "").strip()
    fmt = form.get("format", "png")
    fg, bg = form.get("fg", "#000000"), form.get("bg", "#ffffff")
    size = F.to_int(form.get("size"), 512, 128, 2048, "size")
    ec = form.get("ec", "M")
    logo = None
    lf = request.files.get("logo")
    if lf and lf.filename:
        logo = F.read_upload(lf, 2 * 1024 * 1024, "logo")
    if fmt == "svg":
        return file_response(qr.make_svg(text, fg, bg, size, ec), "image/svg+xml", "qrcode.svg")
    return file_response(qr.make_png(text, fg, bg, size, ec, logo), "image/png", "qrcode.png")


@bp.post("/translate")
def translate_text():
    j = request.get_json(silent=True) or {}
    return jsonify(text=translate.translate(j.get("text", ""), j.get("src", "Autodetect"), j.get("dst", "ur")))


@bp.get("/translate/languages")
def translate_languages():
    return jsonify(languages=[{"code": c, "name": n} for c, n in translate.LANGS.items()])


# ---------------------------------------------------------------- video (jobs)
@bp.post("/video/compress")
def video_compress():
    tmp = F.make_tmp_dir()
    try:
        src = F.save_upload(request.files.get("file"), tmp, Config.MAX_VIDEO_BYTES, "video")
        video.probe(src)                     # fail fast on bad files
        opts = dict(
            preset=request.form.get("preset", "balanced"),
            height=F.to_int(request.form.get("height"), None, 144, 2160, "height"),
            fps=F.to_int(request.form.get("fps"), None, 5, 60, "fps"),
            mute=F.to_bool(request.form.get("mute")),
            start=F.to_float(request.form.get("start"), None, 0, 100000, "start"),
            length=F.to_float(request.form.get("length"), None, 0.5, 100000, "length"),
            fmt="webm" if request.form.get("format") == "webm" else "mp4")
    except Exception:
        F.remove_dir(tmp)
        raise
    job = manager.submit("video-compress", tmp, lambda j: video.compress(j, src, tmp, **opts))
    return jsonify(job=job.id), 202


@bp.post("/video/ocr")
def video_ocr():
    tmp = F.make_tmp_dir()
    try:
        src = F.save_upload(request.files.get("file"), tmp, Config.MAX_VIDEO_BYTES, "video")
        lang = request.form.get("lang", "eng")
        every = F.to_float(request.form.get("every"), 2, 0.5, 60, "interval")
        video.probe(src)
    except Exception:
        F.remove_dir(tmp)
        raise
    job = manager.submit("video-ocr", tmp, lambda j: ocr.video_job(j, src, tmp, lang, every))
    return jsonify(job=job.id), 202


def _job(job_id):
    job = manager.get(job_id)
    if not job:
        raise ApiError("This job was not found or has expired.", 404)
    return job


@bp.get("/job/<job_id>")
def job_status(job_id):
    return jsonify(_job(job_id).public())


@bp.post("/job/<job_id>/cancel")
def job_cancel(job_id):
    job = _job(job_id)
    job.cancel_flag.set()
    return jsonify(ok=True)


@bp.get("/job/<job_id>/download")
def job_download(job_id):
    job = _job(job_id)
    if job.status != "done" or not job.output_path or not os.path.exists(job.output_path):
        raise ApiError("The file is not ready.", 409)
    return send_file(job.output_path, mimetype=job.output_mime, as_attachment=True, download_name=job.output_name,
                     max_age=0)
