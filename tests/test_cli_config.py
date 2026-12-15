"""`vibedapps create --config` validates the spec before the pipeline runs."""

import json

import pytest

from vibedapps import cli


def write_config(tmp_path, **overrides):
    config = tmp_path / "spec.json"
    config.write_text(json.dumps({"projectName": "Demo", **overrides}))
    return config


def test_load_project_config_accepts_valid_spec(tmp_path):
    spec = cli.load_project_config(write_config(tmp_path, backendType="flask", generationStrategy="auto"))
    assert spec.projectName == "Demo"
    assert spec.backendLanguage == "python"
    assert spec.generationStrategy is None


@pytest.mark.parametrize("overrides, message", [
    ({"contractType": "erc9999"}, "contractType"),
    ({"backendType": "flask", "backendLanguage": "javascript"}, "backendLanguage must be python"),
])
def test_load_project_config_exits_on_bad_spec(tmp_path, capsys, overrides, message):
    with pytest.raises(SystemExit) as exc:
        cli.load_project_config(write_config(tmp_path, **overrides))
    assert exc.value.code == 1
    assert message in capsys.readouterr().out


def test_load_project_config_exits_on_missing_file(tmp_path, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.load_project_config(tmp_path / "nope.json")
    assert exc.value.code == 1
    assert "Failed to load config file" in capsys.readouterr().out
