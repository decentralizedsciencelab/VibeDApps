"""The one-at-a-time generation job queue behind the web API."""

import asyncio

from vibedapps.pipeline import ProjectSpec
from vibedapps.web.jobs import JobManager


def spec(name="Demo"):
    return ProjectSpec(projectName=name)


async def wait_for(manager, job_id, status, tries=200):
    for _ in range(tries):
        job = manager.get(job_id)
        if job["status"] == status:
            return job
        await asyncio.sleep(0)
    raise AssertionError(f"job {job_id} never reached {status}: {manager.get(job_id)}")


async def test_jobs_run_in_order_one_at_a_time():
    events = []
    gate = asyncio.Event()

    async def runner(spec, progress):
        events.append(("start", spec.projectName))
        if spec.projectName == "first":
            await gate.wait()
        events.append(("end", spec.projectName))
        return spec.projectName

    manager = JobManager(runner)
    await manager.start()
    first = manager.submit(spec("first"))
    second = manager.submit(spec("second"))
    await wait_for(manager, first, "running")
    assert manager.get(second)["status"] == "queued"
    assert events == [("start", "first")]
    gate.set()
    await wait_for(manager, second, "complete")
    assert events == [("start", "first"), ("end", "first"), ("start", "second"), ("end", "second")]
    await manager.stop()


async def test_progress_updates_stage_and_project_id():
    async def runner(spec, progress):
        progress("generating_contract", 5)
        await asyncio.sleep(0)
        progress("complete", 100)
        return "p1"

    manager = JobManager(runner)
    await manager.start()
    job_id = manager.submit(spec())
    assert manager.get(job_id) == {
        "job_id": job_id, "status": "queued", "stage": None, "progress": 0, "error": None, "project_id": None,
    }
    job = await wait_for(manager, job_id, "complete")
    assert job["stage"] == "complete" and job["progress"] == 100 and job["project_id"] == "p1"
    assert job["error"] is None
    await manager.stop()


async def test_failed_job_does_not_block_next():
    async def runner(spec, progress):
        if spec.projectName == "bad":
            raise RuntimeError("boom")
        return "p2"

    manager = JobManager(runner)
    await manager.start()
    bad = manager.submit(spec("bad"))
    good = manager.submit(spec("good"))
    failed = await wait_for(manager, bad, "failed")
    assert failed["error"] == "boom" and failed["project_id"] is None
    done = await wait_for(manager, good, "complete")
    assert done["project_id"] == "p2"
    await manager.stop()


def test_get_unknown_job_returns_none():
    assert JobManager(lambda s, p: None).get("nope") is None
