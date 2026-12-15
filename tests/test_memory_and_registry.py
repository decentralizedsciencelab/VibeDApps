"""In-memory store and tool registry basics (no network, no Node.js)."""

from vibedapps.memory.memory_store import InMemoryStore
from vibedapps.tools.registry import ToolRegistry


async def test_knowledge_store_round_trip():
    store = InMemoryStore()
    await store.store_knowledge("agent-1", "abi", [{"name": "transfer"}])
    assert await store.get_knowledge("agent-1", "abi") == [{"name": "transfer"}]
    assert await store.get_knowledge("agent-1", "missing") is None
    assert await store.get_knowledge("other-agent", "abi") is None


async def test_clear_memory():
    store = InMemoryStore()
    await store.store_knowledge("agent-1", "k", "v")
    await store.clear_memory("agent-1")
    assert await store.get_knowledge("agent-1", "k") is None


def test_default_tools_registered():
    registry = ToolRegistry()
    registry.register_default_tools()
    names = {tool.name for tool in registry.get_all_tools()}
    assert "hardhat" in names
    # Nothing is "available" before detect_tools() runs
    assert registry.get_available_tools() == []
