"""The agent loop: ask the planner, run the tools it picks, feed the results back."""

from __future__ import annotations

import json
from dataclasses import dataclass

from .llm.base import LLM, LLMError
from .tools import Toolbox, ToolStep

EVENT_MARK = "\n\nEVENT: "

SYSTEM_PROMPT = """\
You are the planner of a home robot. You act only through the tools.

How to work:
- Go to the zone named in the event, then look, before you decide anything.
- When you talk to a person, be brief, calm and kind.
- Finish every mission by calling `notify` once:
  * "critical": an unknown person in the home, a person on the floor, a request
    for help, or no answer to a check-in;
  * "warning": you could not complete the mission;
  * "info": everything is fine (say what you saw).
- After `notify`, reply with a one-line summary and no tool call.

You are not a medical device and you never give medical advice.
Zones you can go to: {zones}
"""


@dataclass
class AgentResult:
    summary: str
    steps: list[ToolStep]
    finished: bool  # False when the planner failed or ran out of steps


def read_event(messages: list[dict]) -> dict | None:
    """The structured event attached to the task message, if there is one."""
    for message in messages:
        content = message.get("content") or ""
        if message.get("role") == "user" and EVENT_MARK in content:
            return json.loads(content.split(EVENT_MARK, 1)[1])
    return None


class Agent:
    def __init__(self, llm: LLM, toolbox: Toolbox, *, max_steps: int = 8) -> None:
        self.llm = llm
        self.toolbox = toolbox
        self.max_steps = max_steps

    def run(self, task: str, event: dict) -> AgentResult:
        zones = ", ".join(sorted(self.toolbox.home.zones))
        messages: list[dict] = [
            {"role": "system", "content": SYSTEM_PROMPT.format(zones=zones)},
            {"role": "user", "content": f"{task}{EVENT_MARK}{json.dumps(event)}"},
        ]
        tools = self.toolbox.schemas()
        first = len(self.toolbox.log)

        for _ in range(self.max_steps):
            try:
                turn = self.llm.chat(messages, tools)
            except LLMError as exc:
                return AgentResult(f"Planner failed: {exc}", self.toolbox.log[first:], False)
            if not turn.tool_calls:
                return AgentResult(turn.content.strip(), self.toolbox.log[first:], True)
            messages.append(
                {
                    "role": "assistant",
                    "content": turn.content,
                    "tool_calls": [
                        {"function": {"name": call.name, "arguments": call.arguments}}
                        for call in turn.tool_calls
                    ],
                }
            )
            for call in turn.tool_calls:
                result = self.toolbox.execute(call)
                messages.append({"role": "tool", "tool_name": call.name, "content": json.dumps(result)})

        return AgentResult("Stopped: step limit reached.", self.toolbox.log[first:], False)
