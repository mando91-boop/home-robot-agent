"""The two missions: inspect a sensor alarm, and check on a person.

The planner decides how to carry out a mission. This module decides what must
be true when it ends: somebody is always told, and evidence of trouble always
becomes a critical alert, whatever the planner said.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .agent import Agent
from .events import Inactivity, SensorEvent
from .home import HomeMap, zone_name
from .llm.base import LLM
from .notify import Alert, Notifier
from .robot.base import Robot
from .tools import Toolbox, ToolStep


@dataclass
class Outcome:
    summary: str
    steps: list[ToolStep]
    alerts: list[Alert]
    safety_net: bool  # True when this module, not the planner, raised an alert


def handle_alarm(
    event: SensorEvent,
    *,
    llm: LLM,
    robot: Robot,
    notifier: Notifier,
    home: HomeMap,
    on_step: Callable[[ToolStep], None] | None = None,
) -> Outcome:
    """A sensor raised an alarm: go there, take a close look, report."""
    toolbox = Toolbox(robot, notifier, home, on_step)
    place = zone_name(event.zone)
    task = (
        f"The {event.kind} sensor '{event.sensor_id}' raised an alarm in the {place}. "
        "Go there, take a close look and report what you find to the owner."
    )
    payload = {"type": "sensor_alarm", "sensor_id": event.sensor_id, "zone": event.zone, "kind": event.kind}
    result = Agent(llm, toolbox).run(task, payload)

    safety_net = False
    if not toolbox.alerts:
        # The owner always gets a report, even when the planner never sent one.
        safety_net = True
        seen = toolbox.observations[-1] if toolbox.observations else None
        body = seen.description if seen else "The robot could not complete the inspection."
        toolbox.send_alert(Alert("warning", f"Alarm in the {place}: inspection incomplete", body, event.zone))

    if not any(alert.level == "critical" for alert in toolbox.alerts):
        robot.goto_zone(home.dock)  # nothing serious: back to the charger
    return Outcome(result.summary, result.steps, toolbox.alerts, safety_net)


def handle_inactivity(
    event: Inactivity,
    *,
    llm: LLM,
    robot: Robot,
    notifier: Notifier,
    home: HomeMap,
    on_step: Callable[[ToolStep], None] | None = None,
) -> Outcome:
    """Nobody has moved for a while: go to the person, ask, listen, alert if needed."""
    toolbox = Toolbox(robot, notifier, home, on_step)
    name = home.care.person_name
    place = zone_name(event.zone)
    task = (
        f"No movement has been detected for {event.minutes:.0f} minutes. {name} was last seen "
        f"in the {place}. Go there, check on them, ask if they are OK and listen to the answer. "
        "Alert the caregiver if they need help or do not answer."
    )
    payload = {
        "type": "inactivity",
        "zone": event.zone,
        "minutes": event.minutes,
        "person_name": name,
        "checkin_timeout_s": home.care.checkin_timeout_s,
    }
    result = Agent(llm, toolbox).run(task, payload)

    # What the robot actually saw and heard outranks what the planner concluded.
    fell = any("person_on_floor" in seen.labels for seen in toolbox.observations)
    replies = [step.result.get("heard") for step in toolbox.log if step.name == "listen" and step.result.get("ok")]
    unanswered = bool(replies) and replies[-1] is None
    reason = None
    if not any(alert.level == "critical" for alert in toolbox.alerts):
        if fell:
            reason = f"{name} appears to be on the floor in the {place}."
        elif unanswered:
            reason = f"{name} did not answer the check-in in the {place}."
        elif not toolbox.alerts:
            reason = "The check-in could not be completed."
    if reason:
        toolbox.send_alert(
            Alert("critical", f"Check on {name} now", f"No movement for {event.minutes:.0f} minutes. {reason}", event.zone)
        )
    return Outcome(result.summary, result.steps, toolbox.alerts, reason is not None)
