"""IntegrationAgent output: the generated project must be runnable as its README says."""

import asyncio
import json

from vibedapps.agents.specialized.integration_agent import IntegrationAgent
from vibedapps.orchestration.generation_context import (
    BackendArtifact,
    ContractArtifact,
    DAppGenerationContext,
    FrontendArtifact,
)

SOURCE = """// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;
contract Demo {
    constructor(address initialOwner, uint256 initialSupply) {}
}
"""


def _integrate(source=SOURCE, abi=None, language="javascript", framework="express"):
    context = DAppGenerationContext(project_id="p1", project_name="Demo", project_description="A demo")
    context.add_contract_artifact(ContractArtifact(name="Demo", source_code=source, abi=abi or []))
    context.backend = BackendArtifact(language=language, framework=framework)
    context.frontend = FrontendArtifact(framework="react")
    result = asyncio.run(IntegrationAgent().specialized_capability(specifications={}, context=context))
    return result["files"]


def test_root_package_json_declares_what_npm_test_needs():
    dev = json.loads(_integrate()["package.json"])["devDependencies"]
    assert "hardhat" in dev
    assert "@nomicfoundation/hardhat-toolbox" in dev
    assert "@openzeppelin/contracts" in dev


def test_deploy_script_exists_and_matches_constructor():
    files = _integrate()
    script = files["scripts/deploy.js"]
    assert 'getContractFactory("Demo")' in script
    assert "deployer.address" in script
    assert "1000000" in script


def test_deploy_script_prefers_abi_constructor():
    abi = [{"type": "constructor", "inputs": [{"type": "string", "name": "greeting"}]}]
    script = _integrate(abi=abi)["scripts/deploy.js"]
    assert '"Test"' in script
    assert "deployer.address" not in script.split("deploy(")[1]


def test_javascript_backend_gets_the_node_contract_service():
    assert "backend/services/contractService.js" in _integrate()


def test_python_backend_does_not_get_a_node_contract_service():
    files = _integrate(language="python", framework="fastapi")
    assert not any(path.endswith(".js") and path.startswith("backend/") for path in files)


def test_generated_project_ignores_secrets_and_build_output():
    ignore = _integrate()[".gitignore"]
    for entry in ("node_modules", ".env", "artifacts", "cache"):
        assert entry in ignore
