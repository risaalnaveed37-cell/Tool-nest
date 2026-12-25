"""Settings for ToolNest. Change the numbers here to change the limits."""
import os
import tempfile

MB = 1024 * 1024


class Config:
    # Used to sign cookies (we do not use sessions yet). Set SECRET_KEY on your server.
    SECRET_KEY = os.environ.get("SECRET_KEY") or os.urandom(24).hex()

    # Whole request size cap (Flask refuses bigger uploads with error 413)
    MAX_CONTENT_LENGTH = 320 * MB

    # Limits per kind of file
    MAX_IMAGE_BYTES = 25 * MB
    MAX_PDF_BYTES = 60 * MB
    MAX_VIDEO_BYTES = 300 * MB
    MAX_VIDEO_SECONDS = 20 * 60
    MAX_IMAGE_PIXELS = 100_000_000      # protects the server from "decompression bomb" images
    MAX_PDF_PAGES = 2000
    MAX_FILES_PER_REQUEST = 40

    # Simple protection against abuse: max API requests per minute for one visitor (IP address)
    RATE_LIMIT_PER_MIN = int(os.environ.get("RATE_LIMIT_PER_MIN", "90"))

    # Temporary files live here and are deleted automatically
    TMP_DIR = os.environ.get("TOOLNEST_TMP") or os.path.join(tempfile.gettempdir(), "toolnest")
    JOB_TTL_SECONDS = 30 * 60
    MAX_PARALLEL_JOBS = int(os.environ.get("MAX_PARALLEL_JOBS", "2"))

    # Set to "1" when the site runs behind a proxy (Render, Railway, Nginx) so the real visitor IP is used
    BEHIND_PROXY = os.environ.get("BEHIND_PROXY", "0") == "1"

    SITE_NAME = "ToolNest"
