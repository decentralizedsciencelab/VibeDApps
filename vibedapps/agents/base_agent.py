import uuid
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from vibedapps.llm.openai_service import OpenAIService
from vibedapps.memory.memory_store import MemoryStore


class AgentConfig(BaseModel):
    """Configuration for an agent."""
    name: str
    description: str
    capabilities: List[str] = Field(default_factory=list)
    model: str = "gpt-4o"
    temperature: float = 0.7
    system_prompt: Optional[str] = None


class BaseAgent(ABC):
    """Base class for all agents in the system.

    Agents run in-process: the pipeline constructs them once and calls
    specialized_capability() directly. Each agent holds its config, a shared
    memory store, and an LLM service (OpenAI-compatible or the Claude CLI
    wrapper — anything with an async generate_completion(messages, model,
    temperature) method).
    """

    def __init__(
            self,
            config: AgentConfig,
            memory_store: MemoryStore,
            llm_service: Optional[OpenAIService] = None,
    ):
        self.id = str(uuid.uuid4())
        self.config = config
        self.memory = memory_store
        self.llm = llm_service or OpenAIService()

    async def chat(self, message_content: str, context: Optional[List[Dict[str, str]]] = None) -> str:
        """Send a single prompt (plus optional prior messages) to the LLM."""
        messages = []
        if self.config.system_prompt:
            messages.append({"role": "system", "content": self.config.system_prompt})
        if context:
            messages.extend(context)
        messages.append({"role": "user", "content": message_content})

        return await self.llm.generate_completion(
            messages=messages,
            model=self.config.model,
            temperature=self.config.temperature,
        )

    @abstractmethod
    async def specialized_capability(self, **kwargs) -> Any:
        """Each agent subclass should implement its specialized capabilities."""
        pass
