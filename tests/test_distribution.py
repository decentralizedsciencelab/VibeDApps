"""Distribution config: wheel/sdist must not ship bytecode caches and must carry the test suite."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYPROJECT = (ROOT / "pyproject.toml").read_text()
MANIFEST = (ROOT / "MANIFEST.in").read_text() if (ROOT / "MANIFEST.in").exists() else ""


def _toml_table(text, name):
    match = re.search(r"^\[" + re.escape(name) + r"\]\n(.*?)(?=^\[|\Z)", text, re.M | re.S)
    return match.group(1) if match else ""


def test_package_data_excludes_bytecode():
    exclude = _toml_table(PYPROJECT, "tool.setuptools.exclude-package-data")
    assert "__pycache__" in exclude
    assert "*.pyc" in exclude


def test_no_bytecode_cache_under_templates():
    templates = ROOT / "vibedapps" / "templates"
    assert not list(templates.rglob("*.pyc"))
    assert not [p for p in templates.rglob("__pycache__") if p.is_dir()]


def test_manifest_grafts_tests_and_excludes_bytecode():
    assert re.search(r"^graft tests$", MANIFEST, re.M)
    assert re.search(r"^global-exclude \*\.pyc$", MANIFEST, re.M)
    assert re.search(r"^global-exclude __pycache__$", MANIFEST, re.M)


def test_dev_extra_installs_build_as_contributing_says():
    dev = re.search(r'^dev = \[(.*?)\]', PYPROJECT, re.M | re.S).group(1)
    assert '"build>=' in dev


def test_ruff_floor_supports_configured_rules():
    dev = re.search(r'^dev = \[(.*?)\]', PYPROJECT, re.M | re.S).group(1)
    floor = re.search(r'"ruff>=(\d+)\.(\d+)', dev)
    assert floor is not None
    assert (int(floor.group(1)), int(floor.group(2))) >= (0, 9)
