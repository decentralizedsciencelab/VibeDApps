"""FastAPI app serving the JSON API and the built web UI.

Only imported by `vibedapps serve` (and the tests), so the core package
keeps working without the `web` extra installed.
"""

import logging
import shutil
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from starlette.background import BackgroundTask

from vibedapps import projects as store
from vibedapps.options import options_payload, validate_spec
from vibedapps.pipeline import ProjectSpec, _safe_project_path
from vibedapps.web.jobs import JobManager, ProgressCallback

logger = logging.getLogger(__name__)

DEFAULT_STATIC_DIR = Path(__file__).parent / "static"

BUILD_COMMAND = "cd web && npm ci && npm run build"

NO_BUILD_PAGE = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>VibeDApps</title></head>
<body style="font-family: system-ui, sans-serif; max-width: 40rem; margin: 4rem auto; line-height: 1.5">
<h1>VibeDApps API is running</h1>
<p>The web UI has not been built. From a clone of the repository run:</p>
<pre style="background:#eee;padding:1rem">{BUILD_COMMAND}</pre>
<p>then restart <code>vibedapps serve</code>. The JSON API under <code>/api/</code> works either way.</p>
</body></html>
"""


async def run_generation(generator, spec: ProjectSpec, projects_dir: Path, progress: ProgressCallback) -> str:
    """One full generation: run the pipeline, save the project, return its id."""
    result = await generator.generate(spec, progress=progress)
    project_id = store.new_project_id(projects_dir)
    store.save_project(generator, result, projects_dir / project_id)
    return project_id


def _validate_spec(spec: ProjectSpec) -> ProjectSpec:
    """Reject values the pipeline has no handling for; map "auto" to None."""
    try:
        return validate_spec(spec)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None


def create_app(generator, projects_dir: Path, static_dir: Optional[Path] = None) -> FastAPI:
    """Build the app around one generator and one project store.

    `generator` needs `async detect_tools()`, `async generate(spec, progress)`
    and `package(result, output_dir)` — i.e. a DAppGenerator or a stand-in.
    """
    projects_dir = Path(projects_dir)
    static_dir = Path(static_dir) if static_dir is not None else DEFAULT_STATIC_DIR

    async def runner(spec: ProjectSpec, progress: ProgressCallback) -> str:
        return await run_generation(generator, spec, projects_dir, progress)

    jobs = JobManager(runner)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            app.state.tools = await generator.detect_tools()
        except Exception:
            logger.exception("tool detection failed; continuing without dev tools")
            app.state.tools = []
        await jobs.start()
        yield
        await jobs.stop()

    app = FastAPI(title="VibeDApps", lifespan=lifespan)

    def project_dir_or_404(project_id: str) -> Path:
        if store.load_metadata(projects_dir, project_id) is None:
            raise HTTPException(status_code=404, detail="Project not found")
        return projects_dir / project_id

    # Routes that touch the JobManager are `async def` so they run on the
    # event loop: asyncio.Queue is not thread-safe, and FastAPI runs plain
    # `def` routes in a threadpool. File-reading routes stay sync so disk
    # IO stays off the loop.
    @app.get("/api/options")
    async def options() -> Dict[str, Any]:
        return options_payload()

    @app.get("/api/tools")
    async def tools() -> Dict[str, Any]:
        return {"tools": app.state.tools}

    @app.post("/api/generate", status_code=202)
    async def generate(spec: ProjectSpec) -> Dict[str, str]:
        return {"job_id": jobs.submit(_validate_spec(spec))}

    @app.get("/api/status/{job_id}")
    async def status(job_id: str) -> Dict[str, Any]:
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found")
        return job

    @app.get("/api/projects")
    def list_projects() -> Dict[str, Any]:
        return {"projects": store.list_projects(projects_dir)}

    @app.get("/api/projects/{project_id}")
    def project(project_id: str) -> Dict[str, Any]:
        meta = store.load_metadata(projects_dir, project_id)
        if meta is None:
            raise HTTPException(status_code=404, detail="Project not found")
        return meta

    @app.get("/api/browse/{project_id}")
    def browse(project_id: str) -> Dict[str, Any]:
        return {"files": store.list_files(project_dir_or_404(project_id))}

    @app.get("/api/file/{project_id}")
    def file(project_id: str, path: str = Query(...)) -> Dict[str, str]:
        project_dir = project_dir_or_404(project_id)
        try:
            content = store.read_file(project_dir, path)
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail="File not found") from None
        except ValueError as e:
            if "too large" in str(e):
                raise HTTPException(status_code=413, detail="File too large to display") from None
            if "binary" in str(e):
                raise HTTPException(status_code=415, detail="Binary file") from None
            raise HTTPException(status_code=404, detail="File not found") from None
        return {"path": path, "content": content}

    @app.get("/api/download/{project_id}")
    def download(project_id: str) -> FileResponse:
        project_dir = project_dir_or_404(project_id)
        tmp = tempfile.mkdtemp(prefix="vibedapps-zip-")
        archive = store.make_zip(project_dir, Path(tmp))
        return FileResponse(
            archive,
            media_type="application/zip",
            filename=f"{project_id}.zip",
            background=BackgroundTask(shutil.rmtree, tmp, ignore_errors=True),
        )

    @app.get("/{path:path}", include_in_schema=False)
    def ui(path: str):
        if path == "api" or path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        index = static_dir / "index.html"
        if not index.is_file():
            return HTMLResponse(NO_BUILD_PAGE)
        try:
            candidate = _safe_project_path(static_dir, path) if path else None
        except ValueError:
            candidate = None
        if candidate is not None and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(index)

    return app
