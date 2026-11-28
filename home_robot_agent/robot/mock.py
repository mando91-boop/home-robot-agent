"""A simulated robot in a simulated home, so everything runs without hardware."""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from typing import Callable, Iterable

from ..home import HomeMap
from .base import Observation, Robot, RobotStatus


@dataclass(frozen=True)
class Scene:
    """What there is to see in a zone."""

    description: str
    labels: tuple[str, ...] = ()


EMPTY = Scene("Nothing unusual. The room is empty.")
BATTERY_PER_MOVE = 0.01


class MockRobot(Robot):
    def __init__(
        self,
        home: HomeMap,
        *,
        world: dict[str, Scene] | None = None,
        replies: Iterable[str | None] = (),
        step_delay: float = 0.0,
        battery: float = 1.0,
        log: Callable[[str], None] | None = None,
    ) -> None:
        self.home = home
        self.zone = home.dock
        self.world = dict(world or {})
        self.battery = battery
        self.step_delay = step_delay
        self.spoken: list[str] = []
        self.trail: list[str] = [self.zone]
        self._replies = deque(replies)  # what the person will answer, in order
        self._log = log or (lambda message: None)

    def goto_zone(self, zone: str) -> bool:
        path = self.home.path(self.zone, zone)
        if path is None:
            return False
        for step in path[1:]:
            if self.battery < BATTERY_PER_MOVE:
                self._log(f"battery empty, stopped in {self.zone}")
                return False
            time.sleep(self.step_delay)
            self._log(f"{self.zone} -> {step}")
            self.zone = step
            self.trail.append(step)
            self.battery -= BATTERY_PER_MOVE
        return True

    def look(self) -> Observation:
        scene = self.world.get(self.zone, EMPTY)
        return Observation(zone=self.zone, description=scene.description, labels=scene.labels)

    def say(self, text: str) -> None:
        self.spoken.append(text)
        self._log(f'says: "{text}"')

    def listen(self, timeout_s: float = 10.0) -> str | None:
        reply = self._replies.popleft() if self._replies else None
        self._log(f'hears: "{reply}"' if reply else "hears: nothing")
        return reply

    def status(self) -> RobotStatus:
        return RobotStatus(zone=self.zone, battery=round(self.battery, 2))
