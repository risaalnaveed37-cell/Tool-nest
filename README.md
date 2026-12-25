# ToolNest (Python / Flask)

Free online tools website. **Backend = Python (Flask)**, front-end = HTML/CSS/JS.

| Tool | Where it runs |
|---|---|
| Image compressor / resizer / converter, Images→PDF, PDF merge / split, QR code, Video compressor, Text extractor (OCR image + video), Background remover, Translator | **Python server** (Pillow, pypdf, img2pdf, qrcode, ffmpeg, Tesseract, rembg) |
| CGPA, Age, Percentage, Zakat, Unit converter, Number to words, CV maker, Case converter, Word counter, Text to speech, Password generator | Browser (JavaScript) — private, instant |

## 1. Run on your own computer (Windows + VS Code)

1. Install **Python 3.10+** from python.org (tick *"Add Python to PATH"*).
2. Open this folder in **VS Code** → Terminal → New Terminal, then:
   ```
   cd backend
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   python app.py
   ```
3. Open **http://127.0.0.1:5000** in your browser. (Or double-click `backend\run_windows.bat` next time.)

Optional, for **text extraction (OCR)**: install Tesseract for Windows from
https://github.com/UB-Mannheim/tesseract/wiki — during setup tick the languages **English** and **Urdu**.
If `tesseract.exe` is not found, add its folder (usually `C:\Program Files\Tesseract-OCR`) to PATH and restart VS Code.
Video tools work after `pip install` (ffmpeg comes bundled with `imageio-ffmpeg`).
The Background remover downloads a small AI model (~5 MB) the first time it is used — the computer needs internet then.

Check what is working: open http://127.0.0.1:5000/api/health

## 2. Run the tests
```
pip install pytest
cd backend
python -m pytest -q tests
```

## 3. Put it on the internet
This site needs a **Python server** (free static hosts like Netlify/GitHub Pages cannot run it).
Easiest: **Render.com** (or Railway / Fly.io) with the included `Dockerfile` (it installs Tesseract with Urdu + ffmpeg):
1. Upload this folder to a GitHub repository.
2. On Render: *New → Web Service → connect the repo → Runtime: Docker*.
3. Add environment variables: `SECRET_KEY` (any long random text). `BEHIND_PROXY=1` is already set in the Dockerfile.
4. Free plans are small (512 MB RAM): turn off the Background remover (delete `rembg`/`onnxruntime` from `requirements.txt`) or use a paid plan; keep video limits low in `config.py`.
5. Before AdSense: replace `your-email@example.com` in `frontend/pages/contact.html` and add your site name in `frontend/pages/*.html` if you want.

## 4. Folder map
```
backend/
  app.py          page routes, sitemap, error pages
  api.py          all /api/... routes
  config.py       limits (file sizes, rate limit)
  services/       processing modules
  tests/          automatic tests

frontend/
  pages/          HTML pages (index + tools/*.html)
  static/         style.css, app.js, vendor/
```

## 5. Safety built in
File size limits, image-bomb protection, PDF page limit, 20-minute video cap, per-visitor rate limit (90 requests/min),
safe file names, ffmpeg run without a shell, temporary files deleted after use (jobs within 30 minutes), generic error messages.
