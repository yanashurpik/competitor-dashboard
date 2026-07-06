"""Shared in-memory job registry.

Background pipelines (intelligence runs, carousel generation) report progress
into `jobs[job_id]` and the dashboard polls GET /api/job/<job_id>.
"""

import threading
import uuid

from .logging_utils import get_logger

log = get_logger("jobs")

jobs: dict[str, dict] = {}


def start_job(runner, *args, extra: dict | None = None, **kwargs) -> str:
    """Register a new job and run `runner(job_id, jobs, *args, **kwargs)` in a
    daemon thread. Returns the 8-char job id."""
    job_id = str(uuid.uuid4())[:8]
    jobs[job_id] = {"status": "running", "progress": 0, "message": "Initializing...",
                    **(extra or {})}
    threading.Thread(target=runner, args=(job_id, jobs, *args), kwargs=kwargs,
                     daemon=True).start()
    log.info(f"job {job_id} started ({getattr(runner, '__name__', 'runner')})")
    return job_id
