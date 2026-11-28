"""The home as the robot sees it: zones, how they connect, and which sensor is where."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Same content as config/home.example.yaml (a test keeps the two in sync).
DEFAULT_HOME: dict[str, Any] = {
    "dock": "dock",
    "zones": {
        "dock": ["hallway"],
        "hallway": ["kitchen", "living_room", "bedroom"],
        "kitchen": [],
        "living_room": [],
        "bedroom": ["bathroom"],
        "bathroom": [],
    },
    "sensors": {
        "door_front": {"zone": "hallway", "kind": "contact"},
        "pir_kitchen": {"zone": "kitchen", "kind": "motion"},
        "pir_living_room": {"zone": "living_room", "kind": "motion"},
        "pir_bedroom": {"zone": "bedroom", "kind": "motion"},
        "pir_bathroom": {"zone": "bathroom", "kind": "motion"},
    },
    "care": {"person_name": "Maria", "inactivity_minutes": 90, "checkin_timeout_s": 20},
}


@dataclass(frozen=True)
class Sensor:
    id: str
    zone: str
    kind: str = "motion"  # "motion" or "contact"


@dataclass(frozen=True)
class CareSettings:
    person_name: str = "there"
    inactivity_minutes: float = 90.0
    checkin_timeout_s: float = 20.0


@dataclass
class HomeMap:
    zones: dict[str, set[str]]  # zone -> zones you can reach from it
    sensors: dict[str, Sensor] = field(default_factory=dict)
    dock: str = "dock"
    care: CareSettings = field(default_factory=CareSettings)

    def __post_init__(self) -> None:
        # Doors work both ways, so every connection is made symmetric.
        links = {zone: set(neighbours) for zone, neighbours in self.zones.items()}
        for zone, neighbours in list(links.items()):
            for other in neighbours:
                if other not in links:
                    raise ValueError(f"zone {zone!r} connects to unknown zone {other!r}")
                links[other].add(zone)
        self.zones = links
        if self.dock not in self.zones:
            raise ValueError(f"dock zone {self.dock!r} is not in the map")
        for sensor in self.sensors.values():
            if sensor.zone not in self.zones:
                raise ValueError(f"sensor {sensor.id!r} is in unknown zone {sensor.zone!r}")

    def path(self, start: str, goal: str) -> list[str] | None:
        """Shortest list of zones from start to goal, both included. None if there is no way."""
        if start not in self.zones or goal not in self.zones:
            return None
        came_from: dict[str, str | None] = {start: None}
        queue = deque([start])
        while queue:
            zone = queue.popleft()
            if zone == goal:
                break
            for nxt in sorted(self.zones[zone]):
                if nxt not in came_from:
                    came_from[nxt] = zone
                    queue.append(nxt)
        if goal not in came_from:
            return None
        path: list[str] = []
        node: str | None = goal
        while node is not None:
            path.append(node)
            node = came_from[node]
        return path[::-1]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "HomeMap":
        sensors = {
            sensor_id: Sensor(sensor_id, spec["zone"], spec.get("kind", "motion"))
            for sensor_id, spec in (data.get("sensors") or {}).items()
        }
        return cls(
            zones={zone: set(neighbours or []) for zone, neighbours in data["zones"].items()},
            sensors=sensors,
            dock=data.get("dock", "dock"),
            care=CareSettings(**(data.get("care") or {})),
        )

    @classmethod
    def load(cls, path: str | Path) -> "HomeMap":
        import yaml

        with open(path, encoding="utf-8") as handle:
            return cls.from_dict(yaml.safe_load(handle))

    @classmethod
    def default(cls) -> "HomeMap":
        return cls.from_dict(DEFAULT_HOME)


def zone_name(zone: str) -> str:
    """'living_room' -> 'living room', for messages meant for people."""
    return zone.replace("_", " ")
