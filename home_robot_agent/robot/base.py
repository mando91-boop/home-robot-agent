"""What the agent needs from a robot. Every backend implements these five actions."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class Observation:
    zone: str
    description: str  # what the robot sees, in plain language
    labels: tuple[str, ...] = ()  # e.g. ("person",), ("pet",), ("person", "person_on_floor")
    image: bytes | None = None  # raw camera frame, when the backend has one


@dataclass(frozen=True)
class RobotStatus:
    zone: str
    battery: float  # 0.0 to 1.0


class Robot(ABC):
    @abstractmethod
    def goto_zone(self, zone: str) -> bool:
        """Drive to a zone. Returns False if the robot could not get there."""

    @abstractmethod
    def look(self) -> Observation:
        """Look around the current zone."""

    @abstractmethod
    def say(self, text: str) -> None:
        """Speak out loud."""

    @abstractmethod
    def listen(self, timeout_s: float = 10.0) -> str | None:
        """Wait for a spoken reply. Returns None if nobody answers in time."""

    @abstractmethod
    def status(self) -> RobotStatus:
        """Where the robot is and how much battery is left."""
