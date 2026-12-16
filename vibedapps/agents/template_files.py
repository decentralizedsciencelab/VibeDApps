"""Shared loader for the template sets shipped under vibedapps/templates/."""

from pathlib import Path
from typing import Dict

PROJECT_NAME_SENTINEL = "__DAPP_TPL_PN_S3NT1NEL__"
TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"
SKIP_NAMES = {".DS_Store", "Thumbs.db"}
SKIP_SUFFIXES = {".pyc", ".pyo"}


def is_template_file(path: Path) -> bool:
    return (
        path.is_file()
        and "__pycache__" not in path.parts
        and path.name not in SKIP_NAMES
        and path.suffix not in SKIP_SUFFIXES
    )


def load_template_set(kind: str, framework: str, project_name: str) -> Dict[str, str]:
    """Load templates/<kind>/<framework>/ as {relative_path: content}.

    Skips bytecode caches and OS metadata files, reads everything as UTF-8,
    and injects the project name in place of the sentinel.
    """
    base = TEMPLATES_DIR / kind / framework
    files: Dict[str, str] = {}
    for path in sorted(base.rglob("*")):
        if is_template_file(path):
            rel = path.relative_to(base).as_posix()
            content = path.read_text(encoding="utf-8")
            files[rel] = content.replace(PROJECT_NAME_SENTINEL, project_name)
    return files
