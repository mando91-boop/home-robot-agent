"""The one thing the agent asks of a planner: given the conversation, what next?"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


class LLMError(RuntimeError):
    """The planner could not answer (model offline, bad response)."""


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict


@dataclass(frozen=True)
class Turn:
    """One planner answer: tool calls to run, or final text when there are none."""

    content: str = ""
    tool_calls: tuple[ToolCall, ...] = ()


class LLM(ABC):
    @abstractmethod
    def chat(self, messages: list[dict], tools: list[dict]) -> Turn: ...
