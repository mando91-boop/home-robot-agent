"""Backend for the Mondo Robotics Beni.

Placeholder. It will be written on top of the official Beni SDK once access is
available. Nothing in this file talks to a real robot yet.

Planned mapping:
    goto_zone -> SDK navigation to a saved point of the home map
    look      -> camera frame, described by a local vision model
    say       -> SDK speech output
    listen    -> microphone audio, transcribed locally
    status    -> SDK telemetry (position, battery)
"""

from __future__ import annotations

from .base import Observation, Robot, RobotStatus

_MESSAGE = "The Beni backend is waiting for the official SDK. Use MockRobot for now."


class BeniRobot(Robot):
    def goto_zone(self, zone: str) -> bool:
        raise NotImplementedError(_MESSAGE)

    def look(self) -> Observation:
        raise NotImplementedError(_MESSAGE)

    def say(self, text: str) -> None:
        raise NotImplementedError(_MESSAGE)

    def listen(self, timeout_s: float = 10.0) -> str | None:
        raise NotImplementedError(_MESSAGE)

    def status(self) -> RobotStatus:
        raise NotImplementedError(_MESSAGE)
