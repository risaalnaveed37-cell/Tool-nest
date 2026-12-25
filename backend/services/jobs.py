"""Background jobs for slow work (video compression, video OCR).

The browser starts a job, then asks "how far along is it?" every second.
Jobs run in a small thread pool, so only a few heavy tasks run at the same time.
"""
import threading
import time
import secrets
from concurrent.futures import ThreadPoolExecutor

try:
    from ..config import Config
except ImportError:
    from config import Config
from .files import remove_dir


class Job:
    def __init__(self, kind, tmp_dir):
        self.id = secrets.token_urlsafe(16)
        self.kind = kind
        self.tmp_dir = tmp_dir
        self.status = "queued"        # queued | running | done | error | cancelled
        self.progress = 0.0           # 0..100
        self.message = "Waiting in line…"
        self.result = {}              # small JSON result for the browser
        self.output_path = None       # file to download when finished
        self.output_name = "result"
        self.output_mime = "application/octet-stream"
        self.error = None
        self.cancel_flag = threading.Event()
        self.created = time.time()
        self.finished = None
        self.lock = threading.Lock()

    def update(self, progress=None, message=None):
        with self.lock:
            if progress is not None:
                self.progress = max(0.0, min(100.0, float(progress)))
            if message is not None:
                self.message = message

    def public(self):
        with self.lock:
            data = {
                "id": self.id, "kind": self.kind, "status": self.status,
                "progress": round(self.progress, 1), "message": self.message, "error": self.error,
            }
            if self.status == "done":
                data["result"] = self.result
                data["has_file"] = bool(self.output_path)
            elif self.status == "running" and self.result.get("partial"):
                data["result"] = self.result      # lets the browser show results as they arrive
            return data


class JobManager:
    def __init__(self):
        self.jobs = {}
        self.lock = threading.Lock()
        self.pool = ThreadPoolExecutor(max_workers=Config.MAX_PARALLEL_JOBS)
        threading.Thread(target=self._janitor, daemon=True).start()

    def submit(self, kind, tmp_dir, func):
        """func(job) does the work. It should call job.update(...) and set job.result / job.output_path."""
        job = Job(kind, tmp_dir)
        with self.lock:
            self.jobs[job.id] = job
        self.pool.submit(self._run, job, func)
        return job

    def _run(self, job, func):
        if job.cancel_flag.is_set():
            job.status = "cancelled"
            job.message = "Cancelled"
            job.finished = time.time()
            return
        job.status = "running"
        job.message = "Working…"
        try:
            func(job)
            if job.cancel_flag.is_set():
                job.status = "cancelled"
                job.message = "Cancelled"
            else:
                job.status = "done"
                job.progress = 100.0
                job.message = "Finished"
        except Exception as e:          # noqa: BLE001 - we want to report every failure to the visitor
            from .errors import ApiError
            job.status = "error"
            job.error = e.message if isinstance(e, ApiError) else "Something went wrong while processing your file."
            if not isinstance(e, ApiError):
                import traceback
                traceback.print_exc()
        finally:
            job.finished = time.time()

    def get(self, job_id):
        with self.lock:
            return self.jobs.get(job_id)

    def _janitor(self):
        while True:
            time.sleep(60)
            now = time.time()
            with self.lock:
                old = [j for j in self.jobs.values() if now - j.created > Config.JOB_TTL_SECONDS]
                for j in old:
                    self.jobs.pop(j.id, None)
            for j in old:
                j.cancel_flag.set()
                remove_dir(j.tmp_dir)


manager = JobManager()
