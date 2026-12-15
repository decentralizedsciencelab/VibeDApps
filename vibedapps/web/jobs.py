"""In-memory generation job queue: one job runs at a time, in submission order."""

import asyncio
import logging
import uuid
from typing import Any, Awaitable, Callable, Dict, Optional

from vibedapps.pipeline import ProjectSpec

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[str, int], None]
Runner = Callable[[ProjectSpec, ProgressCallback], Awaitable[str]]


class JobManager:
    """Queues ProjectSpecs and runs them through `runner` one after another.

    `runner(spec, progress)` performs a whole generation and returns the
    project id. Job state lives only in memory; finished projects are on
    disk, so losing it on restart loses nothing durable.
    """

    def __init__(self, runner: Runner):
        self._runner = runner
        self._jobs: Dict[str, Dict[str, Any]] = {}
        # Created in start(): on Python 3.9 asyncio primitives bind to the
        # loop that is current when they are constructed.
        self._queue: Optional[asyncio.Queue[Any]] = None
        self._worker: Optional[asyncio.Task[None]] = None

    async def start(self) -> None:
        self._queue = asyncio.Queue()
        self._worker = asyncio.create_task(self._work())

    async def stop(self) -> None:
        if self._worker is not None:
            self._worker.cancel()
            await asyncio.gather(self._worker, return_exceptions=True)
            self._worker = None

    def submit(self, spec: ProjectSpec) -> str:
        if self._queue is None:
            raise RuntimeError("JobManager.start() must be awaited before submit()")
        job_id = str(uuid.uuid4())
        self._jobs[job_id] = {
            "status": "queued", "stage": None, "progress": 0, "error": None, "project_id": None,
        }
        self._queue.put_nowait((job_id, spec))
        return job_id

    def get(self, job_id: str) -> Optional[Dict[str, Any]]:
        job = self._jobs.get(job_id)
        if job is None:
            return None
        return {"job_id": job_id, **job}

    async def _work(self) -> None:
        assert self._queue is not None
        while True:
            job_id, spec = await self._queue.get()
            job = self._jobs[job_id]
            job["status"] = "running"

            def progress(stage: str, pct: int, job: Dict[str, Any] = job) -> None:
                job["stage"] = stage
                job["progress"] = pct

            try:
                job["project_id"] = await self._runner(spec, progress)
                job["status"] = "complete"
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.exception("generation job %s failed", job_id)
                job["status"] = "failed"
                job["error"] = str(e)
            finally:
                self._queue.task_done()
