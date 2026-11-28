"""Turns a stream of motion events into 'nobody has moved for too long'."""

from __future__ import annotations

import time
from typing import Callable

from .events import Inactivity


class ActivityMonitor:
    def __init__(self, threshold_minutes: float, clock: Callable[[], float] = time.time) -> None:
        self.threshold_s = threshold_minutes * 60
        self._clock = clock
        self._last_seen: float | None = None
        self._last_zone: str | None = None
        self._fired = False

    def motion(self, zone: str) -> None:
        self._last_seen = self._clock()
        self._last_zone = zone
        self._fired = False

    def check(self) -> Inactivity | None:
        """An Inactivity event, once per quiet period. None until someone has been seen."""
        if self._last_seen is None or self._last_zone is None or self._fired:
            return None
        quiet_s = self._clock() - self._last_seen
        if quiet_s < self.threshold_s:
            return None
        self._fired = True
        return Inactivity(zone=self._last_zone, minutes=quiet_s / 60)
