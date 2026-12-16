"""Template loaders: every shipped template set loads cleanly from package data."""

import shutil

import pytest

from vibedapps.agents import template_files
from vibedapps.agents.specialized.backend_agent import BackendAgent
from vibedapps.agents.specialized.frontend_agent import FrontendAgent
from vibedapps.options import FRONTENDS

BACKEND_TEMPLATES = ["express", "hardhat", "truffle", "minimal_js", "flask", "fastapi", "django", "minimal_py"]
JUNK_MARKERS = ("__pycache__", ".pyc", ".DS_Store")


def _assert_clean(files, project_name):
    assert files, "template set is empty"
    for rel, content in files.items():
        assert not any(marker in rel for marker in JUNK_MARKERS), rel
        assert isinstance(content, str)
        assert template_files.PROJECT_NAME_SENTINEL not in content, rel
    if "package.json" in files:
        assert project_name in files["package.json"]


def _plant_junk(kind, framework, tmp_path, monkeypatch):
    src = template_files.TEMPLATES_DIR / kind / framework
    dst = tmp_path / "templates" / kind / framework
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__"))
    (dst / "__pycache__").mkdir()
    (dst / "__pycache__" / "x.cpython-314.pyc").write_bytes(b"\x00\xff\xfe binary")
    (dst / ".DS_Store").write_bytes(b"\x00\x00\x00\x01Bud1")
    monkeypatch.setattr(template_files, "TEMPLATES_DIR", tmp_path / "templates")


@pytest.mark.parametrize("framework", BACKEND_TEMPLATES)
def test_backend_template_loads(framework):
    agent = object.__new__(BackendAgent)
    files = agent._load_backend_template(framework, "my-proj-name")
    _assert_clean(files, "my-proj-name")


@pytest.mark.parametrize("framework", FRONTENDS)
def test_frontend_template_loads(framework):
    agent = object.__new__(FrontendAgent)
    files = agent._load_frontend_template(framework, "my-proj-name")
    _assert_clean(files, "my-proj-name")


def test_backend_loader_ignores_bytecode_and_dotfiles(tmp_path, monkeypatch):
    _plant_junk("backend", "flask", tmp_path, monkeypatch)

    files = object.__new__(BackendAgent)._load_backend_template("flask", "proj")

    assert "app.py" in files
    _assert_clean(files, "proj")


@pytest.mark.parametrize("framework", FRONTENDS)
def test_frontend_loader_ignores_bytecode_and_dotfiles(framework, tmp_path, monkeypatch):
    _plant_junk("frontend", framework, tmp_path, monkeypatch)

    files = object.__new__(FrontendAgent)._load_frontend_template(framework, "proj")

    _assert_clean(files, "proj")


def test_is_template_file_filters_junk(tmp_path):
    (tmp_path / "__pycache__").mkdir()
    pyc = tmp_path / "__pycache__" / "a.cpython-39.pyc"
    pyc.write_bytes(b"\x00")
    stray_pyc = tmp_path / "b.pyc"
    stray_pyc.write_bytes(b"\x00")
    ds = tmp_path / ".DS_Store"
    ds.write_bytes(b"\x00")
    keep = tmp_path / "keep.py"
    keep.write_text("x = 1\n")

    assert template_files.is_template_file(keep)
    assert not template_files.is_template_file(pyc)
    assert not template_files.is_template_file(stray_pyc)
    assert not template_files.is_template_file(ds)
    assert not template_files.is_template_file(tmp_path)
