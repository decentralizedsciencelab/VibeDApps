"""Tests for the Hardhat test-suite generator."""

import re

from vibedapps.agents.specialized import test_generator_agent
from vibedapps.tools.adapters.openzeppelin import OpenZeppelinAdapter


def _generate(contract_type, features, source, abi=None, name="Demo"):
    agent_cls = test_generator_agent.TestGeneratorAgent
    agent = agent_cls.__new__(agent_cls)
    return agent._generate_test_template(
        contract_name=name,
        contract_abi=abi or [],
        contract_features=features,
        contract_source=source,
        contract_type=contract_type,
    )


def _calls(test_code, var="demo"):
    """Every `<var>.<fn>(` the generated suite would invoke (comments excluded)."""
    live = "\n".join(line for line in test_code.splitlines() if not line.strip().startswith("//"))
    return set(re.findall(rf"{var}(?:\.connect\([^)]*\))?\.(\w+)\(", live))


def _oz(kind, features):
    adapter = OpenZeppelinAdapter.__new__(OpenZeppelinAdapter)
    if kind == "erc20":
        return adapter._generate_erc20("Demo", "DMO", features, {})
    if kind == "erc721":
        return adapter._generate_erc721("Demo", "DMO", features, {})
    return adapter._generate_erc1155("Demo", features, {})


def test_erc721_mintable_uses_safe_mint_not_erc20_api():
    code = _generate("erc721", ["mintable"], _oz("erc721", ["mintable"]))
    calls = _calls(code)
    assert "safeMint" in calls
    assert "mint" not in calls
    assert "transfer" not in calls
    assert "totalSupply" not in calls
    assert "Minting Functionality" in code


def test_erc721_uri_storage_mint_passes_a_string_uri():
    features = ["mintable", "uri_storage"]
    code = _generate("erc721", features, _oz("erc721", features))
    live = "\n".join(line for line in code.splitlines() if not line.strip().startswith("//"))
    mint_calls = re.findall(r"safeMint\(([^)]*)\)", live)
    assert mint_calls
    for args in mint_calls:
        assert '"' in args, f"uri argument missing in safeMint({args})"
        assert "9999" not in args and "nextTokenId" not in args


def test_erc721_burnable_only_has_no_mint_calls():
    code = _generate("erc721", ["burnable"], _oz("erc721", ["burnable"]))
    calls = _calls(code)
    assert "mint" not in calls
    assert "safeMint" not in calls
    assert "transfer" not in calls


def test_erc721_mintable_burnable_burns_minted_token():
    code = _generate("erc721", ["mintable", "burnable"], _oz("erc721", ["mintable", "burnable"]))
    calls = _calls(code)
    assert "burn" in calls
    assert "safeMint" in calls
    assert "transfer" not in calls
    assert "Burning Functionality" in code


def test_erc1155_mintable_uses_four_arg_mint():
    code = _generate("erc1155", ["mintable", "pausable"], _oz("erc1155", ["mintable", "pausable"]))
    assert 'demo.mint(addr1.address, 1, 100, "0x")' in code
    assert "transfer" not in _calls(code)
    assert "pause" in _calls(code)


def test_custom_contract_without_transfer_gets_no_transfer_tests():
    source = "contract Demo {\n    function setValue(uint256 v) public {}\n}\n"
    code = _generate("custom", [], source)
    assert "transfer" not in _calls(code)
    assert "Minting Functionality" not in code
    assert 'describe("Demo"' in code


def test_erc20_full_feature_set_keeps_token_tests():
    code = _generate(
        "erc20",
        ["mintable", "burnable", "pausable"],
        _oz("erc20", ["mintable", "burnable", "pausable"]),
    )
    calls = _calls(code)
    assert {"transfer", "mint", "burn", "pause", "unpause", "totalSupply"} <= calls
    assert "ERC20 Functionality" in code
    assert 'revertedWithCustomError(demo, "EnforcedPause")' in code


def test_compiled_abi_gates_feature_tests():
    abi = [
        {"type": "constructor", "inputs": []},
        {"type": "function", "name": "transfer", "stateMutability": "nonpayable",
         "inputs": [{"name": "to", "type": "address"}, {"name": "amount", "type": "uint256"}]},
        {"type": "function", "name": "balanceOf", "stateMutability": "view",
         "inputs": [{"name": "account", "type": "address"}]},
    ]
    code = _generate("erc20", ["mintable"], "", abi=abi)
    assert "mint" not in _calls(code)
    assert "Minting Functionality" not in code


def test_generic_write_function_tests_do_not_blindly_call():
    abi = [
        {"type": "function", "name": "unpause", "stateMutability": "nonpayable", "inputs": []},
        {"type": "function", "name": "paused", "stateMutability": "view", "inputs": []},
    ]
    code = _generate("custom", [], "", abi=abi)
    assert "unpause" not in _calls(code)
    assert "Should execute unpause successfully" in code


def test_ownable_deployment_check_is_asserted():
    code = _generate("erc721", ["mintable"], _oz("erc721", ["mintable"]))
    assert "expect(await demo.owner()).to.equal(owner.address)" in code
