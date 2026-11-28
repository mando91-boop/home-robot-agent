from home_robot_agent.llm.base import LLM, LLMError, ToolCall, Turn


class ScriptedLLM(LLM):
    """Replays a fixed list of turns, then answers 'done'."""

    def __init__(self, *turns: Turn) -> None:
        self.turns = list(turns)
        self.seen: list[list[dict]] = []

    def chat(self, messages, tools):
        self.seen.append([dict(message) for message in messages])
        return self.turns.pop(0) if self.turns else Turn(content="done")


class OfflineLLM(LLM):
    def chat(self, messages, tools):
        raise LLMError("model offline")


def call(name: str, **arguments) -> Turn:
    return Turn(tool_calls=(ToolCall(name, arguments),))
