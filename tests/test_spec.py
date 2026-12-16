"""ProjectSpec validation and defaults."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from vibedapps import ProjectSpec


def test_minimal_spec_gets_defaults():
    spec = ProjectSpec(projectName="MyToken")
    assert spec.contractType == "erc20"
    assert spec.backendType == "express"
    assert spec.frontendFramework == "react"
    assert spec.securityChecks == {"enabled": True}
    assert spec.deploymentOptions == {"network": "ethereum-sepolia"}
    assert spec.generationStrategy is None


def test_project_name_is_required():
    with pytest.raises(ValidationError):
        ProjectSpec()


def test_example_spec_file_parses():
    example = Path(__file__).parent.parent / "examples" / "erc20.json"
    spec = ProjectSpec(**json.loads(example.read_text()))
    assert spec.projectName
    assert spec.contractType == "erc20"


def test_spec_round_trips_through_dict():
    spec = ProjectSpec(projectName="X", contractFeatures={"mintable": True})
    again = ProjectSpec(**spec.model_dump())
    assert again == spec
