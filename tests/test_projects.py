"""The on-disk project store shared by the CLI and the web server."""

import json
import zipfile
from datetime import datetime

import pytest
from conftest import fake_result

from vibedapps import projects
from vibedapps.pipeline import DAppGenerator
from vibedapps.projects import (
    list_files,
    list_projects,
    load_metadata,
    make_zip,
    new_project_id,
    read_file,
    save_project,
)


class FakeGenerator:
    def package(self, result, output_dir, make_zip=False):
        return DAppGenerator.package(object.__new__(DAppGenerator), result, output_dir, make_zip=make_zip)


def test_save_project_writes_metadata(tmp_path):
    d = save_project(FakeGenerator(), fake_result(), tmp_path / "p1")
    meta = json.loads((d / "metadata.json").read_text())
    assert meta["project_id"] == "test-id"
    assert meta["audit_risk_level"] == "Low"
    assert meta["generation_strategy"] == "llm_only"
    assert "created_at" in meta and meta["spec"]["projectName"] == "Demo"


def test_list_projects_newest_first_and_skips_junk(tmp_path):
    for pid, created in (("p1", "2020-01-01T00:00:00"), ("p2", "2021-01-01T00:00:00")):
        d = save_project(FakeGenerator(), fake_result(), tmp_path / pid)
        meta = json.loads((d / "metadata.json").read_text())
        meta["created_at"] = created
        (d / "metadata.json").write_text(json.dumps(meta))
    (tmp_path / "junk").mkdir()
    (tmp_path / "stray.txt").write_text("x")

    listed = list_projects(tmp_path)
    assert [p["id"] for p in listed] == ["p2", "p1"]
    assert listed[0] == {"id": "p2", "name": "Demo", "contractType": "erc20",
                         "generationStrategy": "llm_only", "createdAt": "2021-01-01T00:00:00"}


def test_list_projects_missing_dir_is_empty(tmp_path):
    assert list_projects(tmp_path / "nope") == []


def test_load_metadata_rejects_bad_ids(tmp_path):
    save_project(FakeGenerator(), fake_result(), tmp_path / "p1")
    assert load_metadata(tmp_path, "p1")["project_id"] == "test-id"
    assert load_metadata(tmp_path, "../etc") is None
    assert load_metadata(tmp_path, "p1/../p1") is None
    assert load_metadata(tmp_path, "nope") is None
    assert load_metadata(tmp_path, "") is None


def test_corrupt_metadata_is_not_a_project(tmp_path):
    save_project(FakeGenerator(), fake_result(), tmp_path / "good")
    for pid, text in (("broken", "{not json"), ("notdict", "[]")):
        (tmp_path / pid).mkdir()
        (tmp_path / pid / "metadata.json").write_text(text)
    assert load_metadata(tmp_path, "broken") is None
    assert load_metadata(tmp_path, "notdict") is None
    assert [p["id"] for p in list_projects(tmp_path)] == ["good"]


def test_list_files_excludes_metadata_and_node_modules(tmp_path):
    d = save_project(FakeGenerator(), fake_result(), tmp_path / "p1")
    (d / "node_modules" / "x").mkdir(parents=True)
    (d / "node_modules" / "x" / "index.js").write_text("")
    (d / ".hidden").write_text("")
    entries = list_files(d)
    paths = {e["path"]: e for e in entries}
    assert paths["contracts"]["type"] == "directory"
    assert paths["contracts/Demo.sol"]["type"] == "file"
    assert paths["contracts/Demo.sol"]["size"] == len("// SPDX-License-Identifier: MIT\ncontract Demo {}\n")
    assert "metadata.json" not in paths and ".hidden" not in paths
    assert not any(p.startswith("node_modules") for p in paths)
    assert [e["path"] for e in entries] == sorted(e["path"] for e in entries)


def test_list_files_skips_symlinks(tmp_path):
    d = save_project(FakeGenerator(), fake_result(), tmp_path / "p1")
    (d / "backend").mkdir(exist_ok=True)
    (d / "backend" / "node").symlink_to(tmp_path / "missing")
    (tmp_path / "outside.txt").write_text("secret")
    (d / "link.txt").symlink_to(tmp_path / "outside.txt")
    (d / "linkdir").symlink_to(tmp_path)
    paths = [e["path"] for e in list_files(d)]
    assert "backend" in paths and "contracts/Demo.sol" in paths
    assert "backend/node" not in paths
    assert "link.txt" not in paths
    assert "linkdir" not in paths and not any(p.startswith("linkdir/") for p in paths)


def test_read_file_returns_text(tmp_path):
    d = save_project(FakeGenerator(), fake_result(), tmp_path / "p1")
    assert read_file(d, "contracts/Demo.sol").startswith("// SPDX")


def test_read_file_refuses_escape_and_symlink_out(tmp_path):
    d = save_project(FakeGenerator(), fake_result(), tmp_path / "p1")
    (tmp_path / "outside.txt").write_text("secret")
    (d / "link.txt").symlink_to(tmp_path / "outside.txt")
    with pytest.raises(FileNotFoundError):
        read_file(d, "../outside.txt")
    with pytest.raises(FileNotFoundError):
        read_file(d, "link.txt")
    with pytest.raises(FileNotFoundError):
        read_file(d, "contracts/missing.sol")


def test_read_file_refuses_large_and_binary(tmp_path):
    d = save_project(FakeGenerator(), fake_result(), tmp_path / "p1")
    (d / "big.txt").write_bytes(b"a" * 1_000_001)
    (d / "bin.dat").write_bytes(b"\xff\xfe\x00\x01")
    with pytest.raises(ValueError, match="too large"):
        read_file(d, "big.txt")
    with pytest.raises(ValueError, match="binary"):
        read_file(d, "bin.dat")


def test_new_project_id_suffixes_on_collision(tmp_path, monkeypatch):
    class FixedDatetime:
        @classmethod
        def now(cls):
            return datetime(2026, 1, 2, 3, 4, 5)

    monkeypatch.setattr(projects, "datetime", FixedDatetime)
    assert new_project_id(tmp_path) == "20260102_030405"
    (tmp_path / "20260102_030405").mkdir()
    assert new_project_id(tmp_path) == "20260102_030405_2"
    (tmp_path / "20260102_030405_2").mkdir()
    assert new_project_id(tmp_path) == "20260102_030405_3"


def test_make_zip_contains_metadata(tmp_path):
    d = save_project(FakeGenerator(), fake_result(), tmp_path / "p1")
    archive = make_zip(d, tmp_path / "out")
    assert archive.suffix == ".zip"
    names = zipfile.ZipFile(archive).namelist()
    assert "metadata.json" in names and "contracts/Demo.sol" in names
