"""On-disk project store shared by the CLI and the web server.

Layout: ``<projects_dir>/<project_id>/`` holds the packaged project plus a
``metadata.json`` written by save_project(). Only directories with that file
count as projects.
"""

import json
import logging
import os
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from vibedapps.pipeline import _safe_project_path

logger = logging.getLogger(__name__)

PROJECTS_DIR = Path.home() / ".vibedapps" / "projects"

PROJECT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")

_SKIP_DIRS = {"node_modules"}


def new_project_id(projects_dir: Path) -> str:
    """Timestamp id, suffixed _2, _3, ... if that directory already exists."""
    base = datetime.now().strftime("%Y%m%d_%H%M%S")
    candidate = base
    n = 1
    while (projects_dir / candidate).exists():
        n += 1
        candidate = f"{base}_{n}"
    return candidate


def save_project(generator, result: Dict[str, Any], project_dir: Path, make_zip: bool = False) -> Path:
    """Package a generation result into project_dir and write its metadata.json."""
    project_dir = Path(project_dir)
    generator.package(result, project_dir, make_zip=make_zip)
    audit = result["files"].get("audit") or {}
    (project_dir / "metadata.json").write_text(json.dumps({
        "spec": result["spec"],
        "project_id": result["project_id"],
        "generation_strategy": result.get("generation_strategy"),
        "tools_used": result.get("tools_used", []),
        "audit_risk_level": audit.get("risk_level"),
        "created_at": datetime.now().isoformat(),
    }, indent=2))
    return project_dir


def load_metadata(projects_dir: Path, project_id: str) -> Optional[Dict[str, Any]]:
    """metadata.json for project_id, or None when the id is malformed or unknown.

    The id check runs before any filesystem access, so ids like ``../x``
    never form a path.
    """
    if not PROJECT_ID_RE.match(project_id or ""):
        return None
    metadata_file = projects_dir / project_id / "metadata.json"
    if not metadata_file.is_file():
        return None
    try:
        meta = json.loads(metadata_file.read_text())
    except (ValueError, OSError) as e:
        logger.warning("ignoring project %s: unreadable metadata.json (%s)", project_id, e)
        return None
    if not isinstance(meta, dict):
        logger.warning("ignoring project %s: metadata.json is not an object", project_id)
        return None
    return meta


def list_projects(projects_dir: Path) -> List[Dict[str, Any]]:
    """Summaries of every project in projects_dir, newest first."""
    if not projects_dir.is_dir():
        return []
    summaries = []
    for child in projects_dir.iterdir():
        meta = load_metadata(projects_dir, child.name) if child.is_dir() else None
        if meta is None:
            continue
        spec = meta.get("spec", {})
        summaries.append({
            "id": child.name,
            "name": spec.get("projectName"),
            "contractType": spec.get("contractType"),
            "generationStrategy": meta.get("generation_strategy"),
            "createdAt": meta.get("created_at"),
        })
    summaries.sort(key=lambda s: s["createdAt"] or "", reverse=True)
    return summaries


def list_files(project_dir: Path) -> List[Dict[str, Any]]:
    """Files and directories under project_dir as relative paths, sorted.

    Skips node_modules, dotfiles/dot-directories, symlinks, and the store's
    own metadata.json.
    """
    entries: List[Dict[str, Any]] = []
    for root, dirs, files in os.walk(project_dir):
        dirs[:] = sorted(
            d for d in dirs
            if d not in _SKIP_DIRS and not d.startswith(".") and not (Path(root) / d).is_symlink()
        )
        rel_root = Path(root).relative_to(project_dir)
        for d in dirs:
            entries.append({"path": str(rel_root / d), "type": "directory", "size": 0})
        for f in files:
            if f.startswith(".") or (rel_root == Path(".") and f == "metadata.json"):
                continue
            if (Path(root) / f).is_symlink():
                continue
            entries.append({
                "path": str(rel_root / f),
                "type": "file",
                "size": (Path(root) / f).stat().st_size,
            })
    entries.sort(key=lambda e: e["path"])
    return entries


def read_file(project_dir: Path, rel_path: str, max_bytes: int = 1_000_000) -> str:
    """UTF-8 text of one project file.

    Raises FileNotFoundError when rel_path escapes the project (including
    through a symlink) or does not exist, ValueError("too large") past
    max_bytes, ValueError("binary file") when the bytes are not UTF-8.
    """
    path = _safe_project_path(Path(project_dir), rel_path)
    if path is None or not path.is_file():
        raise FileNotFoundError(rel_path)
    if path.stat().st_size > max_bytes:
        raise ValueError("too large")
    try:
        return path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("binary file") from None


def make_zip(project_dir: Path, dest_dir: Path) -> Path:
    """Zip project_dir into dest_dir/<project name>.zip and return the archive path."""
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    archive = shutil.make_archive(str(dest_dir / project_dir.name), "zip", root_dir=project_dir)
    return Path(archive)
