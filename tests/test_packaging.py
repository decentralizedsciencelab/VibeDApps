"""Packaging a generation result to disk: layout, path safety, overwrite rules."""

import json

import pytest
from conftest import fake_result

from vibedapps.pipeline import DAppGenerator, _safe_project_path


def test_safe_project_path_rejects_escape(tmp_path):
    assert _safe_project_path(tmp_path, "../evil.txt") is None
    assert _safe_project_path(tmp_path, "a/../../evil.txt") is None
    assert _safe_project_path(tmp_path, "/etc/passwd") is None
    inside = _safe_project_path(tmp_path, "sub/ok.txt")
    assert inside is not None and tmp_path.resolve() in inside.parents


def test_package_writes_expected_layout(tmp_path):
    out = tmp_path / "proj"
    DAppGenerator.package(object.__new__(DAppGenerator), fake_result(), out)
    assert (out / "contracts" / "Demo.sol").exists()
    assert (out / "backend" / "app.js").exists()
    assert (out / "frontend" / "src" / "App.js").exists()
    assert (out / "test" / "Demo.test.js").exists()
    assert (out / "audit" / "security_report.md").exists()
    assert (out / "hardhat.config.js").exists()
    assert (out / "README.md").exists()


def test_hardhat_config_compiles_current_openzeppelin(tmp_path):
    # OpenZeppelin 5.4+ needs solc >= 0.8.24, and those compilers emit
    # cancun opcodes, so the config must pin both or `npm test` fails.
    out = tmp_path / "proj"
    DAppGenerator.package(object.__new__(DAppGenerator), fake_result(), out)
    config = (out / "hardhat.config.js").read_text()
    assert '"0.8.28"' in config
    assert 'evmVersion: "cancun"' in config


def test_security_report_renders_what_the_audit_agent_returns(tmp_path):
    out = tmp_path / "proj"
    DAppGenerator.package(object.__new__(DAppGenerator), fake_result(), out)
    report = (out / "audit" / "security_report.md").read_text()
    assert "Risk Level: Low" in report
    assert "Looks fine overall." in report
    assert "Unbounded mint" in report
    assert "Severity: Low" in report
    assert "Add a supply cap." in report
    assert "Add events for admin actions" in report
    assert "Mark constants immutable" in report


def test_security_report_says_so_when_nothing_was_found(tmp_path):
    out = tmp_path / "proj"
    audit = {"summary": "", "risk_level": "Low", "vulnerabilities": [], "recommendations": [], "gas_optimizations": []}
    DAppGenerator.package(object.__new__(DAppGenerator), fake_result(audit=audit), out)
    report = (out / "audit" / "security_report.md").read_text()
    assert "No vulnerabilities" in report


def test_package_skips_traversal_file_names(tmp_path):
    out = tmp_path / "proj"
    result = fake_result(backend={"files": {"../outside.js": "// escape\n"}})
    DAppGenerator.package(object.__new__(DAppGenerator), result, out)
    assert not (tmp_path / "outside.js").exists()


def test_package_refuses_nonempty_foreign_directory(tmp_path):
    out = tmp_path / "proj"
    out.mkdir()
    (out / "precious.txt").write_text("do not delete")
    with pytest.raises(ValueError):
        DAppGenerator.package(object.__new__(DAppGenerator), fake_result(), out)
    assert (out / "precious.txt").exists()


def test_package_overwrites_previous_generation(tmp_path):
    out = tmp_path / "proj"
    DAppGenerator.package(object.__new__(DAppGenerator), fake_result(), out)
    (out / "metadata.json").write_text(json.dumps({"project_id": "test-id", "spec": {}}))
    (out / "contracts" / "Demo.sol").unlink()
    DAppGenerator.package(object.__new__(DAppGenerator), fake_result(), out)
    assert (out / "contracts" / "Demo.sol").exists()


@pytest.mark.parametrize("metadata", [
    "{}",
    "{not json",
    '{"tool": "other"}',
    '["project_id", "spec"]',
])
def test_package_refuses_directory_with_foreign_metadata(tmp_path, metadata):
    out = tmp_path / "my-dataset"
    (out / "data").mkdir(parents=True)
    (out / "data" / "train.csv").write_text("a,b\n1,2\n")
    (out / "metadata.json").write_text(metadata)
    with pytest.raises(ValueError):
        DAppGenerator.package(object.__new__(DAppGenerator), fake_result(), out)
    assert (out / "data" / "train.csv").exists()
    assert not (out / "contracts").exists()


def test_package_rejects_output_path_that_is_a_file(tmp_path):
    out = tmp_path / "notes.txt"
    out.write_text("keep me")
    with pytest.raises(ValueError):
        DAppGenerator.package(object.__new__(DAppGenerator), fake_result(), out)
    assert out.read_text() == "keep me"
