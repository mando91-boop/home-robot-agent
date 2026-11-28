"""The tools the planner can call, and the record of what it did with them."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .home import HomeMap
from .llm.base import ToolCall
from .notify import LEVELS, Alert, Notifier
from .robot.base import Observation, Robot


@dataclass(frozen=True)
class ToolStep:
    name: str
    arguments: dict
    result: dict


def _function(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required},
        },
    }


class Toolbox:
    def __init__(
        self,
        robot: Robot,
        notifier: Notifier,
        home: HomeMap,
        on_step: Callable[[ToolStep], None] | None = None,
    ) -> None:
        self.robot = robot
        self.notifier = notifier
        self.home = home
        self.log: list[ToolStep] = []
        self.observations: list[Observation] = []
        self.alerts: list[Alert] = []
        self._on_step = on_step
        self._handlers = {
            "goto_zone": self._goto_zone,
            "look": self._look,
            "say": self._say,
            "listen": self._listen,
            "robot_status": self._robot_status,
            "notify": self._notify,
        }

    def schemas(self) -> list[dict]:
        zones = sorted(self.home.zones)
        return [
            _function(
                "goto_zone",
                "Drive the robot to a zone of the home.",
                {"zone": {"type": "string", "enum": zones}},
                ["zone"],
            ),
            _function("look", "Look around the current zone and describe what is there.", {}, []),
            _function(
                "say",
                "Say something out loud to a person nearby.",
                {"text": {"type": "string"}},
                ["text"],
            ),
            _function(
                "listen",
                "Listen for a spoken reply. 'heard' is null when nobody answers.",
                {"timeout_s": {"type": "number"}},
                [],
            ),
            _function("robot_status", "Current zone and battery level of the robot.", {}, []),
            _function(
                "notify",
                "Send a report or an alert to the owner or the caregiver.",
                {
                    "level": {"type": "string", "enum": list(LEVELS)},
                    "title": {"type": "string"},
                    "body": {"type": "string"},
                },
                ["level", "title"],
            ),
        ]

    def execute(self, call: ToolCall) -> dict:
        """Run one tool call. Mistakes come back as a result the planner can read."""
        handler = self._handlers.get(call.name)
        if handler is None:
            result = {"ok": False, "error": f"unknown tool {call.name!r}"}
        else:
            try:
                result = handler(**call.arguments)
            except (TypeError, ValueError) as exc:
                result = {"ok": False, "error": f"bad arguments: {exc}"}
        step = ToolStep(call.name, dict(call.arguments), result)
        self.log.append(step)
        if self._on_step:
            self._on_step(step)
        return result

    def send_alert(self, alert: Alert) -> None:
        self.alerts.append(alert)
        self.notifier.send(alert)

    def _goto_zone(self, zone: str) -> dict:
        if zone not in self.home.zones:
            return {"ok": False, "error": f"unknown zone {zone!r}", "zones": sorted(self.home.zones)}
        ok = self.robot.goto_zone(zone)
        return {"ok": ok, "zone": self.robot.status().zone}

    def _look(self) -> dict:
        seen = self.robot.look()
        self.observations.append(seen)
        return {"ok": True, "zone": seen.zone, "description": seen.description, "labels": list(seen.labels)}

    def _say(self, text: str) -> dict:
        self.robot.say(str(text))
        return {"ok": True}

    def _listen(self, timeout_s: float = 10.0) -> dict:
        return {"ok": True, "heard": self.robot.listen(float(timeout_s))}

    def _robot_status(self) -> dict:
        status = self.robot.status()
        return {"ok": True, "zone": status.zone, "battery": status.battery}

    def _notify(self, level: str, title: str, body: str = "") -> dict:
        if level not in LEVELS:
            level = "warning"  # an alert with a wrong level is still an alert
        self.send_alert(Alert(level, str(title), str(body), self.robot.status().zone))
        return {"ok": True}
