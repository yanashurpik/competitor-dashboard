"""Per-stage loggers, mirrored into the job dict the dashboard polls."""

import logging
from datetime import datetime

_FORMAT = "%(asctime)s %(levelname)-7s [%(name)s] %(message)s"


def get_logger(stage: str) -> logging.Logger:
    logger = logging.getLogger(f"intelligence.{stage}")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(_FORMAT, "%H:%M:%S"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


class JobLogger:
    """Logs to the console AND appends into jobs[job_id]['logs'] so the
    dashboard can show pipeline progress lines."""

    def __init__(self, stage: str, jobs: dict, job_id: str):
        self.stage = stage
        self.jobs = jobs
        self.job_id = job_id
        self.logger = get_logger(stage)

    def bind(self, stage: str) -> "JobLogger":
        return JobLogger(stage, self.jobs, self.job_id)

    def _append(self, prefix: str, msg: str) -> None:
        job = self.jobs.get(self.job_id)
        if isinstance(job, dict):
            job.setdefault("logs", []).append(
                f"[{datetime.now().strftime('%H:%M:%S')}] [{self.stage}] {prefix}{msg}"
            )

    def info(self, msg: str) -> None:
        self.logger.info(msg)
        self._append("", msg)

    def warning(self, msg: str) -> None:
        self.logger.warning(msg)
        self._append("⚠ ", msg)

    def error(self, msg: str) -> None:
        self.logger.error(msg)
        self._append("✕ ", msg)
