"""The JSON API behind the web UI, exercised with a fake generator (no LLM, no Node)."""

import io
import threading
import time
import zipfile

import pytest
from conftest import fake_result

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from vibedapps.pipeline import DAppGenerator  # noqa: E402
from vibedapps.web.server import create_app  # noqa: E402


class FakeGenerator:
    def __init__(self, fail=False):
        self.fail = fail

    async def detect_tools(self):
        return ["hardhat"]

    async def generate(self, spec, progress=None):
        if self.fail:
            raise RuntimeError("llm exploded")
        progress("generating_contract", 5)
        return fake_result()

    def package(self, result, output_dir, make_zip=False):
        return DAppGenerator.package(object.__new__(DAppGenerator), result, output_dir, make_zip=make_zip)


SPEC = {"projectName": "Demo", "projectDescription": "A demo", "contractType": "erc20"}


def make_client(tmp_path, generator=None, static_dir=None):
    app = create_app(generator or FakeGenerator(), tmp_path / "projects", static_dir or tmp_path / "static")
    return TestClient(app)


@pytest.fixture
def client(tmp_path):
    with make_client(tmp_path) as c:
        yield c


def wait_for_status(client, job_id, wanted=("complete", "failed"), tries=50):
    for _ in range(tries):
        job = client.get(f"/api/status/{job_id}").json()
        if job["status"] in wanted:
            return job
        time.sleep(0.05)
    raise AssertionError(f"job never finished: {job}")


def generate(client, body=SPEC):
    response = client.post("/api/generate", json=body)
    assert response.status_code == 202, response.text
    return wait_for_status(client, response.json()["job_id"])


def test_options_and_tools(client):
    options = client.get("/api/options").json()
    assert set(options) == {"contractTypes", "backends", "frontends", "networks", "wallets", "strategies"}
    assert client.get("/api/tools").json() == {"tools": ["hardhat"]}


def test_generate_then_status_then_project_listed(client):
    job = generate(client)
    assert job["status"] == "complete" and job["project_id"]
    project_id = job["project_id"]
    listed = client.get("/api/projects").json()["projects"]
    assert [p["id"] for p in listed] == [project_id]
    detail = client.get(f"/api/projects/{project_id}").json()
    assert detail["audit_risk_level"] == "Low" and detail["spec"]["projectName"] == "Demo"


def test_submit_runs_on_event_loop_thread(tmp_path, monkeypatch):
    # asyncio.Queue is not thread-safe: the route that submits must run on
    # the loop, not in FastAPI's threadpool.
    from vibedapps.web import jobs as jobs_module

    seen = {}
    real_submit = jobs_module.JobManager.submit

    def recording_submit(self, spec):
        seen["submit_thread"] = threading.get_ident()
        return real_submit(self, spec)

    monkeypatch.setattr(jobs_module.JobManager, "submit", recording_submit)

    class LoopThreadGenerator(FakeGenerator):
        async def detect_tools(self):
            seen["loop_thread"] = threading.get_ident()
            return []

    with make_client(tmp_path, LoopThreadGenerator()) as client:
        generate(client)
    assert seen["submit_thread"] == seen["loop_thread"]


def test_corrupt_sibling_metadata_does_not_hide_projects(client, tmp_path):
    project_id = generate(client)["project_id"]
    broken = tmp_path / "projects" / "broken"
    broken.mkdir()
    (broken / "metadata.json").write_text("{not json")
    assert [p["id"] for p in client.get("/api/projects").json()["projects"]] == [project_id]
    assert client.get("/api/projects/broken").status_code == 404


def test_status_unknown_job_is_404(client):
    assert client.get("/api/status/nope").status_code == 404


def test_generate_rejects_unknown_options(client):
    for field, value in (("contractType", "erc9999"), ("backendType", "cobol"),
                         ("frontendFramework", "elm"), ("generationStrategy", "magic")):
        response = client.post("/api/generate", json={**SPEC, field: value})
        assert response.status_code == 422, (field, response.text)
        assert field in response.json()["detail"]


def test_generate_requires_project_name(client):
    assert client.post("/api/generate", json={"contractType": "erc20"}).status_code == 422


def test_generate_derives_backend_language(tmp_path):
    seen = []

    class RecordingGenerator(FakeGenerator):
        async def generate(self, spec, progress=None):
            seen.append(spec)
            return await super().generate(spec, progress)

    with make_client(tmp_path, RecordingGenerator()) as client:
        assert generate(client, {**SPEC, "backendType": "flask"})["status"] == "complete"
        assert generate(client, {**SPEC, "backendType": "express"})["status"] == "complete"
    assert [(s.backendType, s.backendLanguage) for s in seen] == [("flask", "python"), ("express", "javascript")]


def test_generate_rejects_mismatched_backend_language(client):
    response = client.post("/api/generate", json={**SPEC, "backendType": "flask", "backendLanguage": "javascript"})
    assert response.status_code == 422
    assert "backendLanguage" in response.json()["detail"]


def test_generate_accepts_auto_strategy(client):
    job = generate(client, {**SPEC, "generationStrategy": "auto"})
    assert job["status"] == "complete"


def test_project_id_traversal_is_404(client):
    for bad in ("..%2F..", "x%2Fy", "..", "nope"):
        for route in ("projects", "browse", "download"):
            assert client.get(f"/api/{route}/{bad}").status_code == 404, (route, bad)
        assert client.get(f"/api/file/{bad}", params={"path": "x"}).status_code == 404


def test_browse_and_file(client):
    project_id = generate(client)["project_id"]
    files = client.get(f"/api/browse/{project_id}").json()["files"]
    assert {"path": "contracts/Demo.sol", "type": "file", "size": 49} in files
    assert not any(f["path"] == "metadata.json" for f in files)

    good = client.get(f"/api/file/{project_id}", params={"path": "contracts/Demo.sol"})
    assert good.status_code == 200
    assert good.json()["path"] == "contracts/Demo.sol" and good.json()["content"].startswith("// SPDX")
    assert client.get(f"/api/file/{project_id}", params={"path": "../../etc/passwd"}).status_code == 404
    assert client.get(f"/api/file/{project_id}", params={"path": "contracts/missing.sol"}).status_code == 404
    assert client.get(f"/api/file/{project_id}", params={"path": "a\x00b"}).status_code == 404
    assert client.get(f"/api/file/{project_id}").status_code == 422


def test_file_too_large_and_binary(client, tmp_path):
    project_id = generate(client)["project_id"]
    project_dir = tmp_path / "projects" / project_id
    (project_dir / "big.txt").write_bytes(b"a" * 1_000_001)
    (project_dir / "bin.dat").write_bytes(b"\xff\xfe\x00\x01")
    assert client.get(f"/api/file/{project_id}", params={"path": "big.txt"}).status_code == 413
    assert client.get(f"/api/file/{project_id}", params={"path": "bin.dat"}).status_code == 415


def test_download_is_zip_with_metadata(client):
    project_id = generate(client)["project_id"]
    response = client.get(f"/api/download/{project_id}")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert f"{project_id}.zip" in response.headers["content-disposition"]
    names = zipfile.ZipFile(io.BytesIO(response.content)).namelist()
    assert "metadata.json" in names and "contracts/Demo.sol" in names


def test_failed_generation_marks_job_failed(tmp_path):
    with make_client(tmp_path, FakeGenerator(fail=True)) as client:
        job = generate(client)
        assert job["status"] == "failed" and job["error"] == "llm exploded"
        assert client.get("/api/projects").json()["projects"] == []


def test_root_without_build_shows_instructions(client):
    response = client.get("/")
    assert response.status_code == 200 and "npm run build" in response.text
    assert client.get("/api/options").status_code == 200


def test_root_with_build_serves_index_and_spa_fallback(tmp_path):
    static = tmp_path / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<html>ui</html>")
    (static / "assets" / "x.js").write_text("console.log(1)")
    with make_client(tmp_path, static_dir=static) as client:
        assert client.get("/").text == "<html>ui</html>"
        assert client.get("/projects").text == "<html>ui</html>"
        assert client.get("/projects/20260101_000000").text == "<html>ui</html>"
        assert client.get("/assets/x.js").text == "console.log(1)"
        assert client.get("/a%00b").text == "<html>ui</html>"
        assert client.get("/api/nope").status_code == 404
