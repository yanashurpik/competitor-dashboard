"""Structured logging for the carousel pipelines.

Each pipeline stage gets its own named logger (carousel.scrape, carousel.plan,
carousel.imagegen, carousel.render, carousel.pipeline). A JobLogger binds a
stage logger to a job so every line is BOTH:
  - emitted through stdlib logging (console / any configured handlers)
  - appended to jobs[job_id]["logs"] for the dashboard UI
"""

import logging
from datetime import datetime

_FORMAT = "%(asctime)s %(levelname)-7s [%(name)s] %(message)s"
_DATEFMT = "%H:%M:%S"

_configured = False


def _ensure_configured() -> None:
    global _configured
    if _configured:
        return
    root = logging.getLogger("carousel")
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(_FORMAT, datefmt=_DATEFMT))
        root.addHandler(handler)
        root.setLevel(logging.INFO)
        root.propagate = False
    _configured = True


def get_logger(stage: str) -> logging.Logger:
    """Return the logger for a pipeline stage, e.g. get_logger('plan')."""
    _ensure_configured()
    return logging.getLogger(f"carousel.{stage}")


class JobLogger:
    """Stage logger bound to a job — mirrors every line into the job's UI log."""

    def __init__(self, stage: str, jobs: dict | None = None, job_id: str | None = None):
        self.stage = stage
        self.jobs = jobs
        self.job_id = job_id
        self._logger = get_logger(stage)

    def bind(self, stage: str) -> "JobLogger":
        """A sibling logger for another stage, sharing the same job."""
        return JobLogger(stage, self.jobs, self.job_id)

    def _append_to_job(self, msg: str) -> None:
        if self.jobs is None or self.job_id is None:
            return
        job = self.jobs.get(self.job_id)
        if isinstance(job, dict):
            line = f"[{datetime.now().strftime('%H:%M:%S')}] [{self.stage}] {msg}"
            job.setdefault("logs", []).append(line)

    def info(self, msg: str) -> None:
        self._logger.info(msg)
        self._append_to_job(msg)

    def warning(self, msg: str) -> None:
        self._logger.warning(msg)
        self._append_to_job(f"⚠ {msg}")

    def error(self, msg: str) -> None:
        self._logger.error(msg)
        self._append_to_job(f"✕ {msg}")
