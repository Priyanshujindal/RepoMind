"""
Minimal async job queue.

Every heavy operation — repo clone + walk + LLM summarize now, graph
build and chat retrieval later — should be submitted here instead of
awaited directly inside a route handler. That's what stops one user's
large repo from holding up every other request the process is handling.

WHAT THIS IS: jobs run as asyncio tasks inside the same FastAPI process.
Combined with FastAPI's async event loop, this alone gets you non-blocking
request handling — the HTTP handler returns a job_id immediately instead
of blocking for the full clone+parse+LLM duration, and other requests
(auth checks, GitHub status, a second /summarize call) keep being served
while the first job runs in the background.

WHAT THIS IS NOT: real multi-process / multi-machine load balancing. All
jobs still share one process's CPU — a genuinely CPU-heavy parse job can
still starve the event loop, and none of this survives a process restart
or scales across machines. That requires swapping this class for one
backed by Celery+Redis (or RabbitMQ): `submit()` would push a message onto
a queue instead of calling `asyncio.create_task`, and workers would run
in separate, independently-scalable processes/containers.

The public interface (`submit` / `get_job`) is written to match that
future version on purpose — routers call these two methods and nothing
else, so when the Celery-backed queue is ready, only this file gets
replaced; `routers/summarize.py` doesn't change.
"""
import asyncio
import logging
import uuid
from typing import Awaitable, Callable

from .models import Job, JobStatus

logger = logging.getLogger(__name__)


class InMemoryJobQueue:
    def __init__(self):
        self._jobs: dict[str, Job] = {}

    def submit(self, coro_fn: Callable[..., Awaitable[dict]], *args, **kwargs) -> str:
        """Register a job and schedule it to run in the background. Returns the job id immediately."""
        job_id = str(uuid.uuid4())
        self._jobs[job_id] = Job(id=job_id, status=JobStatus.PENDING)
        asyncio.create_task(self._run(job_id, coro_fn, *args, **kwargs))
        return job_id

    async def _run(self, job_id: str, coro_fn: Callable[..., Awaitable[dict]], *args, **kwargs) -> None:
        job = self._jobs[job_id]
        job.status = JobStatus.RUNNING
        try:
            job.result = await coro_fn(job_id, *args, **kwargs)
            job.status = JobStatus.DONE
        except Exception as e:
            logger.exception("Job %s failed", job_id)
            job.error = str(e)
            job.status = JobStatus.ERROR
        finally:
            import time
            job.updated_at = time.time()

    def get_job(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)


# Process-wide singleton for now. A Celery-backed queue wouldn't need this
# pattern (state lives in Redis instead), which is fine — this is exactly
# the kind of thing that's expected to change at that swap point.
job_queue = InMemoryJobQueue()
