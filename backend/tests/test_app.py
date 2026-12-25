"""Run with:  python -m pytest -q     (from the project folder)"""
import io, json, os, subprocess, sys, time, zipfile
from urllib.parse import unquote

import pytest
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import app as flask_app            # noqa: E402
from services import ocr, video              # noqa: E402

HAS_OCR = bool(ocr.available_languages())


@pytest.fixture()
def client():
    flask_app.config["TESTING"] = True
    import api
    api._hits.clear()
    return flask_app.test_client()


def photo(w=2400, h=1600):
    import random
    random.seed(3)
    im = Image.new("RGB", (w, h), (30, 80, 150)); d = ImageDraw.Draw(im)
    for _ in range(150):
        x, y, r = random.randint(0, w), random.randint(0, h), random.randint(20, 160)
        d.ellipse((x - r, y - r, x + r, y + r), fill=tuple(random.randint(0, 255) for _ in range(3)))
    b = io.BytesIO(); im.save(b, "PNG"); return b.getvalue()


def text_image(text, w=900, h=300):
    im = Image.new("RGB", (w, h), "white"); d = ImageDraw.Draw(im)
    try:
        f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 90)
    except OSError:
        f = ImageFont.load_default(90)
    d.text((40, 90), text, fill="black", font=f)
    b = io.BytesIO(); im.save(b, "PNG"); return b.getvalue()


def pdf_bytes(n):
    ims = [Image.new("RGB", (300, 400), (i * 40 % 255, 90, 150)) for i in range(n)]
    b = io.BytesIO(); ims[0].save(b, "PDF", save_all=True, append_images=ims[1:]); return b.getvalue()


def post(client, url, **fields):
    data = {}
    for k, v in fields.items():
        if isinstance(v, tuple): data[k] = (io.BytesIO(v[0]), v[1])
        elif isinstance(v, list): data[k] = [(io.BytesIO(b), n) for b, n in v]
        else: data[k] = v
    return client.post(url, data=data, content_type="multipart/form-data")


def meta(r): return json.loads(unquote(r.headers["X-ToolNest-Meta"]))


# ---------------------------------------------------------------- pages
def test_pages(client):
    for u in ["/", "/about", "/privacy", "/contact", "/robots.txt", "/sitemap.xml", "/manifest.webmanifest",
              "/static/style.css", "/static/app.js", "/api/health"]:
        assert client.get(u).status_code == 200, u
    from app import tool_slugs
    for s in tool_slugs():
        assert client.get(f"/tools/{s}").status_code == 200, s
    assert client.get("/tools/nope").status_code == 404
    assert client.get("/nothing").status_code == 404
    assert client.get("/api/nothing").get_json()["error"]
    assert b"/tools/image-compressor" in client.get("/sitemap.xml").data
    assert client.get("/static/../app.py").status_code in (400, 404)


# ---------------------------------------------------------------- images
def test_compress_target(client):
    r = post(client, "/api/image/compress", file=(photo(), "a.png"), mode="target", target_kb="60", format="jpeg")
    assert r.status_code == 200 and len(r.data) <= 60 * 1024
    m = meta(r); assert m["width"] >= 1000          # shrinks gently, not to a thumbnail
    assert Image.open(io.BytesIO(r.data)).format == "JPEG"


def test_compress_bad(client):
    assert post(client, "/api/image/compress", file=(b"hello", "a.png")).status_code == 400
    assert client.post("/api/image/compress").status_code == 400


def test_resize_convert(client):
    r = post(client, "/api/image/resize", file=(photo(), "a.png"), width="413", height="531", mode="fill", format="jpeg")
    assert Image.open(io.BytesIO(r.data)).size == (413, 531)
    r = post(client, "/api/image/convert", file=(photo(400, 300), "a.png"), format="webp")
    assert Image.open(io.BytesIO(r.data)).format == "WEBP"
    assert post(client, "/api/image/convert", file=(photo(40, 30), "a.png"), format="exe").status_code == 400


# ---------------------------------------------------------------- pdf
def test_pdf(client):
    r = post(client, "/api/pdf/merge", files=[(pdf_bytes(2), "a.pdf"), (pdf_bytes(3), "b.pdf")])
    assert r.status_code == 200 and meta(r)["pages"] == 5
    assert post(client, "/api/pdf/merge", files=[(pdf_bytes(2), "a.pdf")]).status_code == 400
    r = post(client, "/api/pdf/split", file=(pdf_bytes(5), "a.pdf"), mode="extract", ranges="1-2,5")
    assert meta(r)["pages"] == 3
    r = post(client, "/api/pdf/split", file=(pdf_bytes(5), "a.pdf"), mode="every", every="2")
    assert len(zipfile.ZipFile(io.BytesIO(r.data)).namelist()) == 3
    assert post(client, "/api/pdf/split", file=(pdf_bytes(5), "a.pdf"), mode="extract", ranges="99").status_code == 400
    assert post(client, "/api/pdf/info", file=(pdf_bytes(4), "a.pdf")).get_json()["pages"] == 4
    assert post(client, "/api/pdf/info", file=(b"not pdf", "a.pdf")).status_code == 400
    r = post(client, "/api/pdf/from-images", files=[(photo(500, 300), "1.png"), (photo(300, 500), "2.png")], size="a4")
    assert meta(r)["pages"] == 2 and r.data.startswith(b"%PDF")


# ---------------------------------------------------------------- qr / translate
def test_qr(client):
    r = client.post("/api/qr", json={"text": "https://example.com", "format": "png", "size": 400})
    assert r.status_code == 200 and Image.open(io.BytesIO(r.data)).format == "PNG"
    r = client.post("/api/qr", json={"text": "hi", "format": "svg"})
    assert r.data.startswith(b"<svg")
    assert client.post("/api/qr", json={"text": ""}).status_code == 400
    assert client.post("/api/qr", json={"text": "x", "fg": "red"}).status_code == 400
    try:
        import cv2, numpy as np
        png = client.post("/api/qr", json={"text": "scan me", "size": 600}).data
        got, _, _ = cv2.QRCodeDetector().detectAndDecode(cv2.imdecode(np.frombuffer(png, np.uint8), 1))
        assert got == "scan me"
    except ImportError:
        pass


def test_translate_mock(client, monkeypatch):
    import services.translate as T
    class R:
        def json(self): return {"responseData": {"translatedText": "سلام"}, "responseStatus": 200}
    monkeypatch.setattr(T.requests, "get", lambda *a, **k: R())
    T._translate_chunk.cache_clear()
    r = client.post("/api/translate", json={"text": "hello", "src": "en", "dst": "ur"})
    assert r.get_json()["text"] == "سلام"
    assert client.post("/api/translate", json={"text": "", "dst": "ur"}).status_code == 400
    assert client.post("/api/translate", json={"text": "x" * 6000, "dst": "ur"}).status_code == 400


# ---------------------------------------------------------------- OCR
@pytest.mark.skipif(not HAS_OCR, reason="Tesseract not installed")
def test_ocr_image(client):
    r = post(client, "/api/image/ocr", file=(text_image("TOOLNEST 12345"), "t.png"), lang="eng")
    j = r.get_json(); assert "TOOLNEST" in j["text"].upper() and "12345" in j["text"] and j["words"]
    assert post(client, "/api/image/ocr", file=(text_image("x"), "t.png"), lang="zzz").status_code == 400


def make_video(path, texts, per=2, size=(640, 360)):
    d = os.path.dirname(path); frames = os.path.join(d, "fr"); os.makedirs(frames, exist_ok=True)
    n = 0
    for t in texts:
        for _ in range(per * 5):
            n += 1; im = Image.new("RGB", size, "white"); ImageDraw.Draw(im).text((30, 120), t, fill="black", font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 60))
            im.save(os.path.join(frames, f"f{n:04d}.png"))
    subprocess.run([video.ffmpeg_path(), "-y", "-loglevel", "error", "-framerate", "5", "-i", os.path.join(frames, "f%04d.png"),
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=%d" % (n // 5), "-shortest",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", path], check=True)


def wait_job(client, jid, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        j = client.get(f"/api/job/{jid}").get_json()
        if j["status"] in ("done", "error", "cancelled"): return j
        time.sleep(0.4)
    raise AssertionError("job timeout")


def test_video_compress(client, tmp_path):
    src = str(tmp_path / "v.mp4"); make_video(src, ["HELLO VIDEO", "SECOND SCREEN"], per=3)
    r = post(client, "/api/video/compress", file=(open(src, "rb").read(), "v.mp4"), preset="small", height="180", mute="1")
    assert r.status_code == 202
    j = wait_job(client, r.get_json()["job"]); assert j["status"] == "done", j
    jid = j["id"]; out = client.get(f"/api/job/{jid}/download")
    assert out.status_code == 200 and out.mimetype == "video/mp4"
    p = tmp_path / "o.mp4"; p.write_bytes(out.data)
    info = video.probe(str(p)); assert info["height"] == 180 and not info["has_audio"]
    assert client.get("/api/job/doesnotexist").status_code == 404
    assert post(client, "/api/video/compress", file=(b"garbage", "v.mp4")).status_code == 400


@pytest.mark.skipif(not HAS_OCR, reason="Tesseract not installed")
def test_video_ocr(client, tmp_path):
    src = str(tmp_path / "v.mp4"); make_video(src, ["HELLO VIDEO", "HELLO VIDEO", "SECOND SCREEN"], per=2)
    r = post(client, "/api/video/ocr", file=(open(src, "rb").read(), "v.mp4"), lang="eng", every="1")
    j = wait_job(client, r.get_json()["job"]); assert j["status"] == "done", j
    items = j["result"]["items"]; txt = " ".join(i["text"] for i in items).upper()
    assert "HELLO" in txt and "SECOND" in txt
    assert len(items) <= 3 and items[0]["thumb"].startswith("data:image/jpeg")


def test_job_cancel(client, tmp_path):
    src = str(tmp_path / "v.mp4"); make_video(src, ["A", "B"], per=2)
    r = post(client, "/api/video/compress", file=(open(src, "rb").read(), "v.mp4"))
    jid = r.get_json()["job"]; assert client.post(f"/api/job/{jid}/cancel").status_code == 200
    assert wait_job(client, jid)["status"] in ("cancelled", "done")


# ---------------------------------------------------------------- safety
def test_rate_limit(client, monkeypatch):
    from config import Config
    monkeypatch.setattr(Config, "RATE_LIMIT_PER_MIN", 5)
    codes = [client.get("/api/health").status_code for _ in range(8)]
    assert codes[:5] == [200] * 5 and 429 in codes[5:]


def test_too_large(client, monkeypatch):
    from config import Config
    monkeypatch.setattr(Config, "MAX_IMAGE_BYTES", 1000)
    assert post(client, "/api/image/compress", file=(photo(), "a.png")).status_code == 413


def test_filename_tricks(client):
    r = post(client, "/api/image/convert", file=(photo(100, 80), "../../etc/passwd.png"), format="png")
    assert r.status_code == 200 and "/" not in r.headers["Content-Disposition"].replace("attachment; filename*=UTF-8''", "")


def test_bg_remove_falls_back_when_ai_missing(client, monkeypatch):
    import services.bgremove as B
    monkeypatch.setattr(B, "_get_session", lambda: (_ for _ in ()).throw(B.ApiError("model missing", 503)))
    im = Image.new("RGB", (300, 200), (240, 240, 240)); ImageDraw.Draw(im).ellipse((100, 50, 200, 150), fill=(200, 30, 30))
    b = io.BytesIO(); im.save(b, "PNG")
    r = post(client, "/api/bg/remove", file=(b.getvalue(), "a.png"))
    assert r.status_code == 200 and meta(r)["method"] in ("grabcut", "simple") and "model missing" in meta(r)["note"]
    out = Image.open(io.BytesIO(r.data)); assert out.getpixel((3, 3))[3] == 0 and out.getpixel((150, 100))[3] == 255
    r = post(client, "/api/bg/remove", file=(b.getvalue(), "a.png"), mode="ai")      # forced AI -> honest error
    assert r.status_code == 503


def test_crop(client):
    r = post(client, "/api/image/crop", file=(photo(1000, 600), "a.png"), x="100", y="50", w="400", h="300", format="png")
    assert r.status_code == 200 and Image.open(io.BytesIO(r.data)).size == (400, 300)
    r = post(client, "/api/image/crop", file=(photo(1000, 600), "a.png"), x="0", y="0", w="500", h="300", shape="circle", format="jpeg")
    im = Image.open(io.BytesIO(r.data)); assert im.format == "PNG" and im.size == (300, 300) and im.getpixel((2, 2))[3] == 0 and im.getpixel((150, 150))[3] == 255
    r = post(client, "/api/image/crop", file=(photo(1000, 600), "a.png"), x="900", y="500", w="900", h="900", format="jpeg", out_width="50")
    assert r.status_code == 200 and Image.open(io.BytesIO(r.data)).width == 50      # box is limited to the photo


def make_text_pdf():
    from reportlab.pdfgen import canvas
    b = io.BytesIO(); c = canvas.Canvas(b)
    for i in range(2):
        c.setFont("Helvetica", 16); c.drawString(72, 750, f"ToolNest test page {i + 1}")
        for n in range(10): c.drawString(72, 700 - n * 20, f"Line {n} of the converted document about Python and Flask.")
        c.showPage()
    c.save(); return b.getvalue()


def test_pdf_to_word(client):
    r = post(client, "/api/pdf/to-word", file=(make_text_pdf(), "doc.pdf"))
    assert r.status_code == 200 and meta(r)["pages"] == 2
    z = zipfile.ZipFile(io.BytesIO(r.data)); assert b"ToolNest test page 1" in z.read("word/document.xml")
    r = post(client, "/api/pdf/to-word", file=(pdf_bytes(2), "scan.pdf"))               # pictures only
    assert r.status_code == 400 and "scanned" in r.get_json()["error"]
    assert post(client, "/api/pdf/to-word", file=(b"nope", "x.pdf")).status_code == 400
