"""Helpers for safely reading uploads and handling temporary files."""
import os
import re
import shutil
import uuid

from werkzeug.utils import secure_filename

try:
    from ..config import Config
except ImportError:
    from config import Config
from .errors import ApiError

CHUNK = 1024 * 256


def read_upload(storage, max_bytes, label="file"):
    """Read an uploaded file into memory, refusing files that are too big."""
    if storage is None or not getattr(storage, "filename", ""):
        raise ApiError(f"Please choose a {label}.")
    data = bytearray()
    while True:
        chunk = storage.stream.read(CHUNK)
        if not chunk:
            break
        data.extend(chunk)
        if len(data) > max_bytes:
            raise ApiError(f"That {label} is too big. The limit is {max_bytes // (1024 * 1024)} MB.", 413)
    if not data:
        raise ApiError(f"That {label} is empty.")
    return bytes(data)


def save_upload(storage, folder, max_bytes, label="file"):
    """Stream an upload to disk (for big files like video). Returns the saved path."""
    if storage is None or not getattr(storage, "filename", ""):
        raise ApiError(f"Please choose a {label}.")
    ext = os.path.splitext(secure_filename(storage.filename))[1].lower()[:10]
    if not re.fullmatch(r"\.[a-z0-9]{1,8}", ext or ""):
        ext = ".bin"
    path = os.path.join(folder, "input" + ext)
    size = 0
    with open(path, "wb") as f:
        while True:
            chunk = storage.stream.read(CHUNK)
            if not chunk:
                break
            size += len(chunk)
            if size > max_bytes:
                f.close()
                os.remove(path)
                raise ApiError(f"That {label} is too big. The limit is {max_bytes // (1024 * 1024)} MB.", 413)
            f.write(chunk)
    if size == 0:
        raise ApiError(f"That {label} is empty.")
    return path


def get_files(request, field="files", max_files=None):
    files = [f for f in request.files.getlist(field) if f and f.filename]
    if not files:
        raise ApiError("Please choose at least one file.")
    limit = max_files or Config.MAX_FILES_PER_REQUEST
    if len(files) > limit:
        raise ApiError(f"Please send at most {limit} files at a time.")
    return files


def make_tmp_dir():
    os.makedirs(Config.TMP_DIR, exist_ok=True)
    path = os.path.join(Config.TMP_DIR, uuid.uuid4().hex)
    os.makedirs(path)
    return path


def remove_dir(path):
    shutil.rmtree(path, ignore_errors=True)


def safe_name(name, default="file"):
    name = secure_filename(name or "") or default
    return name[:80]


def base_name(name):
    return os.path.splitext(safe_name(name))[0] or "file"


def to_int(value, default, lo=None, hi=None, name="value"):
    if value in (None, ""):
        return default
    try:
        n = int(float(value))
    except (TypeError, ValueError):
        raise ApiError(f"{name} must be a number.")
    if lo is not None and n < lo:
        raise ApiError(f"{name} must be at least {lo}.")
    if hi is not None and n > hi:
        raise ApiError(f"{name} must be at most {hi}.")
    return n


def to_float(value, default, lo=None, hi=None, name="value"):
    if value in (None, ""):
        return default
    try:
        n = float(value)
    except (TypeError, ValueError):
        raise ApiError(f"{name} must be a number.")
    if n != n or n in (float("inf"), float("-inf")):
        raise ApiError(f"{name} must be a number.")
    if lo is not None and n < lo:
        raise ApiError(f"{name} must be at least {lo}.")
    if hi is not None and n > hi:
        raise ApiError(f"{name} must be at most {hi}.")
    return n


def to_bool(value, default=False):
    if value is None:
        return default
    return str(value).lower() in ("1", "true", "yes", "on")
