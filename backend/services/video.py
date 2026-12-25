"""Video tools powered by ffmpeg (installed with `pip install imageio-ffmpeg`, or system ffmpeg)."""
import os
import re
import shutil
import subprocess

try:
    from ..config import Config
except ImportError:
    from config import Config
from .errors import ApiError

PRESETS = {"high": 19, "balanced": 23, "small": 28}   # CRF: lower number = better quality, bigger file


def ffmpeg_path():
    try:
        import imageio_ffmpeg
        p = imageio_ffmpeg.get_ffmpeg_exe()
        if p and os.path.exists(p):
            return p
    except Exception:       # noqa: BLE001
        pass
    p = shutil.which("ffmpeg")
    if not p:
        raise ApiError("Video tools are not available on this server (ffmpeg is missing).", 503)
    return p


def probe(path):
    """Returns dict(duration, width, height, fps, has_audio) by reading `ffmpeg -i` output."""
    proc = subprocess.run([ffmpeg_path(), "-hide_banner", "-i", path], capture_output=True, text=True,
                          errors="replace", timeout=60)
    text = proc.stderr
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text)
    if not m:
        raise ApiError("This file is not a video that we can read.")
    duration = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    v = re.search(r"Stream #[^\n]*Video:[^\n]*?,\s*(\d{2,5})x(\d{2,5})", text)
    if not v:
        raise ApiError("No video picture was found in this file.")
    w, h = int(v[1]), int(v[2])
    rot = re.search(r"rotate\s*:\s*(-?\d+)", text) or re.search(r"rotation of (-?[\d.]+) degrees", text)
    if rot and abs(int(float(rot[1]))) % 180 == 90:
        w, h = h, w
    fps = re.search(r"(\d+(?:\.\d+)?)\s*fps", text)
    if duration > Config.MAX_VIDEO_SECONDS:
        raise ApiError(f"Video is too long. Maximum is {Config.MAX_VIDEO_SECONDS // 60} minutes.", 413)
    return {"duration": duration, "width": w, "height": h,
            "fps": float(fps[1]) if fps else 30.0, "has_audio": "Audio:" in text}


def compress(job, src, out_dir, preset="balanced", height=None, fps=None, mute=False,
             start=None, length=None, fmt="mp4"):
    """Re-encodes the video. Updates job.progress. Sets job.output_*"""
    info = probe(src)
    crf = PRESETS.get(preset, 23)
    webm = fmt == "webm"
    out = os.path.join(out_dir, "compressed." + ("webm" if webm else "mp4"))

    filters = []
    if height and height < info["height"]:
        filters.append(f"scale=-2:{int(height)}:flags=lanczos")
    if fps and fps < info["fps"] - 0.5:
        filters.append(f"fps={int(fps)}")
    cmd = [ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y"]
    if start:
        cmd += ["-ss", str(float(start))]
    cmd += ["-i", src]
    if length:
        cmd += ["-t", str(float(length))]
    if filters:
        cmd += ["-vf", ",".join(filters)]
    if webm:
        cmd += ["-c:v", "libvpx-vp9", "-crf", str(crf + 8), "-b:v", "0", "-row-mt", "1", "-deadline", "good", "-cpu-used", "4"]
    else:
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    if mute or not info["has_audio"]:
        cmd += ["-an"]
    else:
        cmd += ["-c:a", "libopus" if webm else "aac", "-b:a", "96k"]
    cmd += ["-progress", "pipe:1", "-nostats", out]

    total = float(length) if length else max(0.1, info["duration"] - float(start or 0))
    total = min(total, info["duration"])
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
    job.update(1, "Compressing video…")
    try:
        for line in proc.stdout:
            if job.cancel_flag.is_set():
                proc.kill()
                return
            if line.startswith("out_time_ms="):
                try:
                    done = int(line.split("=")[1]) / 1_000_000
                    job.update(min(99, done / total * 100))
                except ValueError:
                    pass
        proc.wait()
    finally:
        if proc.poll() is None:
            proc.kill()
    if proc.returncode != 0 or not os.path.exists(out) or os.path.getsize(out) == 0:
        raise ApiError("This video could not be compressed. Try another file or a different format.")
    job.output_path = out
    job.output_name = "compressed." + ("webm" if webm else "mp4")
    job.output_mime = "video/webm" if webm else "video/mp4"
    orig = os.path.getsize(src)
    new = os.path.getsize(out)
    job.result = {"original_size": orig, "new_size": new, "duration": round(info["duration"], 1),
                  "width": info["width"], "height": min(info["height"], int(height)) if height else info["height"]}
