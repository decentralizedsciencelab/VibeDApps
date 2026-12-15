"""The option lists the CLI wizard and the web form share."""

import pytest

from vibedapps.options import BACKENDS, CONTRACT_FEATURES, options_payload, validate_spec
from vibedapps.pipeline import ProjectSpec


def test_options_payload_shape():
    payload = options_payload()
    assert set(payload) == {"contractTypes", "backends", "frontends", "networks", "wallets", "strategies"}
    assert payload["contractTypes"]["erc20"] == ["mintable", "burnable", "pausable", "snapshot", "permit"]
    assert payload["backends"]["flask"] == "python"
    assert payload["strategies"][0] == "auto"
    assert "ethereum-sepolia" in payload["networks"]


def test_cli_reexports_options():
    from vibedapps import cli
    assert cli.CONTRACT_FEATURES is CONTRACT_FEATURES and cli.BACKENDS is BACKENDS


@pytest.mark.parametrize("field, value", [
    ("contractType", "erc9999"), ("backendType", "cobol"),
    ("frontendFramework", "elm"), ("generationStrategy", "magic"),
])
def test_validate_spec_rejects_unknown_values(field, value):
    with pytest.raises(ValueError, match=field):
        validate_spec(ProjectSpec(projectName="x", **{field: value}))


def test_validate_spec_rejects_mismatched_backend_language():
    with pytest.raises(ValueError, match="backendLanguage must be python"):
        validate_spec(ProjectSpec(projectName="x", backendType="flask", backendLanguage="javascript"))


def test_validate_spec_reports_every_problem():
    with pytest.raises(ValueError) as exc:
        validate_spec(ProjectSpec(projectName="x", contractType="erc9999", frontendFramework="elm"))
    assert "contractType" in str(exc.value) and "frontendFramework" in str(exc.value)


def test_validate_spec_derives_backend_language():
    spec = validate_spec(ProjectSpec(projectName="x", backendType="flask"))
    assert spec.backendLanguage == "python"
    spec = validate_spec(ProjectSpec(projectName="x", backendType="flask", backendLanguage="python"))
    assert spec.backendLanguage == "python"


def test_validate_spec_maps_auto_strategy_to_none():
    assert validate_spec(ProjectSpec(projectName="x", generationStrategy="auto")).generationStrategy is None
    assert validate_spec(ProjectSpec(projectName="x", generationStrategy="hybrid")).generationStrategy == "hybrid"
    assert validate_spec(ProjectSpec(projectName="x")).generationStrategy is None
