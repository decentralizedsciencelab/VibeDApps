"""Regression tests for bugs found in the open-source readiness review."""

import asyncio
import os

import pytest

from vibedapps.agents.specialized.smart_contract_agent import SmartContractAgent
from vibedapps.errors.exceptions import ConfigurationError
from vibedapps.errors.retry import RetryConfig
from vibedapps.llm.claude_cli_service import ClaudeCLIService
from vibedapps.llm.openai_service import OpenAIService
from vibedapps.tools.adapters.openzeppelin import OpenZeppelinAdapter
from vibedapps.tools.executor import ToolExecutor


def test_sanitize_contract_name():
    sanitize = SmartContractAgent._sanitize_contract_name
    assert sanitize("MyToken") == "MyToken"
    assert sanitize("My Token") == "MyToken"
    assert sanitize("3d-marketplace") == "C3dMarketplace"
    assert sanitize("!!!") == "MyContract"
    assert sanitize("my_token v2") == "MyTokenV2"


def test_erc721_multi_extension_overrides():
    adapter = OpenZeppelinAdapter.__new__(OpenZeppelinAdapter)
    code = adapter._generate_erc721("MyNFT", "NFT", ["enumerable", "uri_storage"], {})
    # Solidity requires explicit overrides when both extensions are inherited
    assert "override(ERC721, ERC721Enumerable)" in code
    assert "override(ERC721, ERC721URIStorage)" in code
    assert "override(ERC721, ERC721Enumerable, ERC721URIStorage)" in code


def test_erc721_uri_storage_mint_sets_token_uri():
    adapter = OpenZeppelinAdapter.__new__(OpenZeppelinAdapter)
    code = adapter._generate_erc721("MyNFT", "NFT", ["mintable", "uri_storage"], {})
    assert "function safeMint(address to, string memory uri) public onlyOwner" in code
    assert "_setTokenURI(tokenId, uri);" in code


def test_erc721_mint_without_uri_storage_takes_only_recipient():
    adapter = OpenZeppelinAdapter.__new__(OpenZeppelinAdapter)
    code = adapter._generate_erc721("MyNFT", "NFT", ["mintable"], {})
    assert "function safeMint(address to) public onlyOwner" in code
    assert "_setTokenURI" not in code


def test_hardhat_adapter_config_pins_solc_and_evm():
    from vibedapps.tools.adapters.hardhat import HardhatAdapter
    adapter = HardhatAdapter.__new__(HardhatAdapter)
    config = adapter._generate_hardhat_config({})
    assert '"0.8.28"' in config
    assert 'evmVersion: "cancun"' in config


def test_erc20_pausable_update_override():
    adapter = OpenZeppelinAdapter.__new__(OpenZeppelinAdapter)
    code = adapter._generate_erc20("MyToken", "MTK", ["pausable"], {})
    assert "override(ERC20, ERC20Pausable)" in code


def test_erc1155_honors_requested_features():
    adapter = OpenZeppelinAdapter.__new__(OpenZeppelinAdapter)
    code = adapter._generate_erc1155(
        "MyMulti", ["mintable", "burnable", "pausable", "supply_tracking"], {}
    )
    assert "ERC1155Burnable" in code
    assert "ERC1155Pausable" in code
    assert "ERC1155Supply" in code
    assert "function pause() public onlyOwner" in code
    assert "function unpause() public onlyOwner" in code
    assert "function mint(" in code
    assert "override(ERC1155, ERC1155Pausable, ERC1155Supply)" in code

    code = adapter._generate_erc1155("MyMulti", ["pausable"], {})
    assert "override(ERC1155, ERC1155Pausable)" in code
    assert "ERC1155Supply" not in code

    code = adapter._generate_erc1155("MyMulti", [], {})
    assert "Pausable" not in code
    assert "Burnable" not in code
    assert "function mint(" not in code
    assert "_update" not in code


def test_erc20_premint_must_be_numeric():
    adapter = OpenZeppelinAdapter.__new__(OpenZeppelinAdapter)
    code = adapter._generate_erc20("MyToken", "MTK", [], {"premint": "1000; selfdestruct"})
    assert "selfdestruct" not in code
    code = adapter._generate_erc20("MyToken", "MTK", [], {"premint": "1000"})
    assert "_mint(msg.sender, 1000" in code


def test_executor_masks_secret_args():
    masked = ToolExecutor._display_command(
        "forge", ["script", "--private-key", "0xdeadbeef"], secret_args=["0xdeadbeef"]
    )
    assert "0xdeadbeef" not in masked
    assert "***" in masked


def test_executor_env_merges_over_os_environ():
    merged = ToolExecutor._merged_env({"FOO": "1"})
    assert merged["FOO"] == "1"
    assert merged.get("PATH") == os.environ.get("PATH")
    assert ToolExecutor._merged_env(None) is None


async def test_claude_cli_missing_binary_message():
    service = ClaudeCLIService(cli_path="/nonexistent/claude-binary")
    with pytest.raises(RuntimeError, match="not found"):
        await service.generate_completion([{"role": "user", "content": "hi"}])


async def test_openai_service_constructs_without_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    service = OpenAIService()  # must not raise at construction
    with pytest.raises(ConfigurationError):
        _ = service.client


def test_retry_config_rejects_zero_attempts():
    with pytest.raises(ValueError):
        RetryConfig(max_attempts=0)


def test_memory_store_lock_binds_to_running_loop():
    # On Python 3.9 asyncio primitives bind to the loop current at creation;
    # the store must therefore create them lazily inside the running loop.
    # Construct synchronously (no loop running), then contend the lock under
    # asyncio.run: the critical sections never yield, so one task holds the
    # lock across an await to push the others onto the waiter queue.
    from vibedapps.memory.memory_store import InMemoryStore
    store = InMemoryStore()

    async def hold_lock():
        async with store._knowledge_lock:
            await asyncio.sleep(0.01)

    async def write_all():
        await asyncio.gather(
            hold_lock(), *(store.store_knowledge("a", f"k{i}", i) for i in range(5))
        )

    async def read_all():
        return [await store.get_knowledge("a", f"k{i}") for i in range(5)]

    asyncio.run(write_all())
    assert asyncio.run(read_all()) == [0, 1, 2, 3, 4]


def test_dao_template_uses_oz_v5_governor_api():
    agent = SmartContractAgent.__new__(SmartContractAgent)
    code = agent._get_dao_template("MyDao")
    # the contract identifier must match contract_name / the .sol file / the artifact lookup
    assert "contract MyDao is Governor" in code
    assert "MyDaoGovernor" not in code
    # v4-only shapes that do not compile against @openzeppelin/contracts 5.x
    assert "IGovernor" not in code
    assert "_execute(" not in code
    assert "supportsInterface" not in code
    # v5 mandatory overrides
    for fn in ("proposalNeedsQueuing", "proposalThreshold", "_queueOperations", "_executeOperations"):
        assert f"function {fn}(" in code
    assert "override(Governor, GovernorSettings)" in code
    assert "override(Governor, GovernorVotesQuorumFraction)" in code
    assert "override(Governor, GovernorTimelockControl)" in code


FAKE_COMPILE_ERROR = (
    "WARNING: You are currently using Node.js v25.9.0, which is not supported by Hardhat.\n"
    "See https://v2.hardhat.org/nodejs-versions\n"
    'TypeError: Invalid contract specified in override list: "Ownable".\n'
    "Error HH600: Compilation failed\n"
)


def _fake_tool_result(command, success=True):
    from vibedapps.tools.models import ToolExecutionResult
    return ToolExecutionResult(
        command=command, exit_code=0 if success else 1, stdout="", stderr="",
        execution_time=0.0, success=success, error_message=None if success else FAKE_COMPILE_ERROR,
    )


def _install_fake_hardhat(monkeypatch, llm_output, compiled_sources, llm_calls=None):
    """Agent wired to fake Hardhat/OZ/LLM.

    llm_output is one reply or a list of replies (one per LLM call, last one
    repeated); llm_calls, when given, collects each call's messages.
    """
    import json
    import re
    from pathlib import Path

    import vibedapps.agents.specialized.smart_contract_agent as sca

    class FakeHardhat:
        def __init__(self, executor):
            pass

        async def validate_installation(self):
            return True

        async def initialize_project(self, project_path, config=None):
            return _fake_tool_result("init")

        async def compile_contracts(self, project_path, options=None):
            project_dir = Path(project_path)
            for sol in (project_dir / "contracts").glob("*.sol"):
                source = sol.read_text()
                compiled_sources.append(source)
                if "BROKEN" in source:
                    return _fake_tool_result("compile", success=False)
                name = re.search(r"contract (\w+)", source).group(1)
                abi = [{"type": "function", "name": m} for m in re.findall(r"function (\w+)\(", source)]
                art_dir = project_dir / "artifacts" / "contracts" / sol.name
                art_dir.mkdir(parents=True, exist_ok=True)
                (art_dir / f"{name}.json").write_text(
                    json.dumps({"abi": abi, "bytecode": f"0x{len(compiled_sources):02d}"})
                )
            return _fake_tool_result("compile")

    class FakeOZ:
        def __init__(self, executor):
            pass

        async def validate_installation(self):
            return True

        async def initialize_project(self, project_path, config=None):
            return _fake_tool_result("oz")

        def get_contract_template(self, *args, **kwargs):
            return "pragma solidity ^0.8.20;\ncontract Demo {\n    function a() public {}\n}\n"

    replies = llm_output if isinstance(llm_output, list) else [llm_output]
    calls = llm_calls if llm_calls is not None else []

    class FakeLLM:
        async def generate_completion(self, messages, model=None, temperature=None):
            calls.append([dict(m) for m in messages])
            return replies[min(len(calls), len(replies)) - 1]

    monkeypatch.setattr(sca, "HardhatAdapter", FakeHardhat)
    monkeypatch.setattr(sca, "OpenZeppelinAdapter", FakeOZ)
    return SmartContractAgent(llm_service=FakeLLM(), tool_registry=object())


async def test_hybrid_recompiles_llm_enhanced_contract(monkeypatch):
    compiled = []
    enhanced = "pragma solidity ^0.8.20;\ncontract Demo {\n    function a() public {}\n    function b() public {}\n}"
    agent = _install_fake_hardhat(monkeypatch, enhanced, compiled)

    result = await agent._generate_with_hybrid_strategy({"projectName": "Demo", "contractType": "erc20"})

    assert result["contract_code"] == enhanced
    assert len(compiled) == 2 and compiled[-1] == enhanced
    assert [f["name"] for f in result["abi"]] == ["a", "b"]
    assert result["bytecode"] == "0x02"
    assert result["compilation_success"] is True
    assert result.get("abi_stale") is not True


async def test_hybrid_keeps_tool_output_when_enhancement_fails_to_compile(monkeypatch):
    compiled = []
    enhanced = "pragma solidity ^0.8.20;\ncontract Demo {\n    function b() public { BROKEN }\n}\n"
    agent = _install_fake_hardhat(monkeypatch, enhanced, compiled)

    result = await agent._generate_with_hybrid_strategy({"projectName": "Demo", "contractType": "erc20"})

    assert "BROKEN" not in result["contract_code"]
    assert [f["name"] for f in result["abi"]] == ["a"]
    assert result["bytecode"] == "0x01"
    assert result["compilation_success"] is True
    assert result["enhanced_with_llm"] is False


async def test_hybrid_repairs_enhancement_using_compiler_error(monkeypatch):
    compiled, calls = [], []
    broken = "pragma solidity ^0.8.20;\ncontract Demo {\n    function b() public { BROKEN }\n}\n"
    fixed = "pragma solidity ^0.8.20;\ncontract Demo {\n    function a() public {}\n    function c() public {}\n}\n"
    agent = _install_fake_hardhat(monkeypatch, [broken, fixed], compiled, calls)

    result = await agent._generate_with_hybrid_strategy({"projectName": "Demo", "contractType": "erc20"})

    assert len(calls) == 2
    repair = calls[1]
    assert repair[-2]["role"] == "assistant"
    assert repair[-2]["content"].strip() == broken.strip()
    assert repair[-1]["role"] == "user"
    assert 'Invalid contract specified in override list: "Ownable"' in repair[-1]["content"]
    assert "Demo" in repair[-1]["content"]
    assert result["contract_code"].strip() == fixed.strip()
    assert [f["name"] for f in result["abi"]] == ["a", "c"]
    assert result["enhanced_with_llm"] is True


async def test_hybrid_tries_one_repair_then_keeps_tool_output(monkeypatch):
    from vibedapps.orchestration.generation_context import DAppGenerationContext

    compiled, calls = [], []
    broken = "pragma solidity ^0.8.20;\ncontract Demo {\n    function b() public { BROKEN }\n}\n"
    agent = _install_fake_hardhat(monkeypatch, broken, compiled, calls)
    context = DAppGenerationContext(project_id="p", project_name="Demo", project_description="d")

    result = await agent._generate_with_hybrid_strategy({"projectName": "Demo", "contractType": "erc20"}, context)

    assert len(calls) == 2
    assert "BROKEN" not in result["contract_code"]
    assert [f["name"] for f in result["abi"]] == ["a"]
    assert result["enhanced_with_llm"] is False
    assert context.fallback_occurred is True
    assert "after 1 repair attempt" in context.fallback_reason


async def test_hybrid_does_not_retry_when_first_enhancement_compiles(monkeypatch):
    compiled, calls = [], []
    enhanced = "pragma solidity ^0.8.20;\ncontract Demo {\n    function a() public {}\n    function b() public {}\n}"
    agent = _install_fake_hardhat(monkeypatch, enhanced, compiled, calls)

    await agent._generate_with_hybrid_strategy({"projectName": "Demo", "contractType": "erc20"})

    assert len(calls) == 1


def test_compiler_error_excerpt_drops_node_noise_and_caps_length():
    excerpt = SmartContractAgent._compiler_error_excerpt(FAKE_COMPILE_ERROR)
    assert 'Invalid contract specified in override list: "Ownable"' in excerpt
    assert "Node.js" not in excerpt
    assert "hardhat.org" not in excerpt
    long = SmartContractAgent._compiler_error_excerpt("TypeError: x\n" * 2000)
    assert len(long) <= 4000
