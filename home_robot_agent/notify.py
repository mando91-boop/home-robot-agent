"""Reports and alerts for the owner or the caregiver."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

LEVELS = ("info", "warning", "critical")


@dataclass(frozen=True)
class Alert:
    level: str
    title: str
    body: str = ""
    zone: str | None = None


class Notifier(ABC):
    @abstractmethod
    def send(self, alert: Alert) -> None: ...


class ConsoleNotifier(Notifier):
    def send(self, alert: Alert) -> None:
        line = f"  ALERT  [{alert.level.upper()}] {alert.title}"
        if alert.body:
            line += f" - {alert.body}"
        print(line)


class MemoryNotifier(Notifier):
    """Keeps the alerts in a list. Used by the tests."""

    def __init__(self) -> None:
        self.alerts: list[Alert] = []

    def send(self, alert: Alert) -> None:
        self.alerts.append(alert)
