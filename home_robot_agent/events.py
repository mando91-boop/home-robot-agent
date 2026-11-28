"""Things that happen in the home and start a robot mission."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SensorEvent:
    """A sensor was triggered (motion seen, door opened)."""

    sensor_id: str
    zone: str
    kind: str


@dataclass(frozen=True)
class Inactivity:
    """Nobody has moved for a while. `zone` is where the person was last seen."""

    zone: str
    minutes: float
