"""A planner with no model: fixed rules behind the same tool-calling interface.

It makes the demo and the tests deterministic, and it is the baseline a real
model has to beat.
"""

from __future__ import annotations

import json

from ..agent import read_event
from ..home import zone_name
from .base import LLM, ToolCall, Turn

HELP_WORDS = ("help", "hurt", "pain", "fell", "fallen", "dizzy", "aiuto", "male", "caduta", "caduto")


def _call(name: str, **arguments) -> Turn:
    return Turn(tool_calls=(ToolCall(name, arguments),))


class RulePlanner(LLM):
    def chat(self, messages: list[dict], tools: list[dict]) -> Turn:
        event = read_event(messages)
        if event is None:
            return Turn(content="No event to handle.")
        # Latest result of each tool that has already run.
        results = {
            message.get("tool_name"): json.loads(message["content"])
            for message in messages
            if message.get("role") == "tool"
        }
        if event.get("type") == "sensor_alarm":
            return self._alarm(event, results)
        if event.get("type") == "inactivity":
            return self._check_in(event, results)
        return Turn(content=f"No rule for event type {event.get('type')!r}.")

    def _alarm(self, event: dict, results: dict) -> Turn:
        zone = event["zone"]
        place = zone_name(zone)
        if "notify" in results:
            return Turn(content=f"Inspection of the {place} finished and reported.")
        if "goto_zone" not in results:
            return _call("goto_zone", zone=zone)
        if not results["goto_zone"].get("ok"):
            return _call(
                "notify",
                level="warning",
                title=f"Could not reach the {place}",
                body=f"Sensor {event['sensor_id']} raised an alarm but the robot could not get there.",
            )
        if "look" not in results:
            return _call("look")
        seen = results["look"]
        labels = seen.get("labels", [])
        if "person" in labels:
            level, title = "critical", f"Person detected in the {place}"
        elif "pet" in labels:
            level, title = "info", f"False alarm in the {place}: it was a pet"
        else:
            level, title = "info", f"Nothing found in the {place}"
        return _call("notify", level=level, title=title, body=seen.get("description", ""))

    def _check_in(self, event: dict, results: dict) -> Turn:
        zone = event["zone"]
        place = zone_name(zone)
        name = event["person_name"]
        if "goto_zone" not in results:
            return _call("goto_zone", zone=zone)
        if not results["goto_zone"].get("ok"):
            if "notify" in results:
                return Turn(content="Could not reach the person; caregiver alerted.")
            return _call(
                "notify",
                level="critical",
                title=f"Could not reach {name}",
                body=f"No movement for {event['minutes']:.0f} minutes and the robot could not get to the {place}.",
            )
        if "look" not in results:
            return _call("look")
        seen = results["look"]

        if "person_on_floor" in seen.get("labels", []):
            if "notify" not in results:
                return _call(
                    "notify",
                    level="critical",
                    title=f"{name} may have fallen in the {place}",
                    body=seen.get("description", ""),
                )
            if "say" not in results:
                return _call("say", text=f"{name}, I have called for help. Stay where you are, someone is coming.")
            return Turn(content="Possible fall; caregiver alerted.")

        if "say" not in results:
            return _call("say", text=f"Hi {name}, I haven't seen you for a while. Is everything OK?")
        if "listen" not in results:
            return _call("listen", timeout_s=event["checkin_timeout_s"])
        if "notify" in results:
            return Turn(content="Check-in finished and reported.")
        reply = results["listen"].get("heard")
        if reply is None:
            return _call(
                "notify",
                level="critical",
                title=f"No answer from {name}",
                body=f"No movement for {event['minutes']:.0f} minutes and no reply to the check-in in the {place}.",
            )
        if any(word in reply.lower() for word in HELP_WORDS):
            return _call("notify", level="critical", title=f"{name} asked for help", body=f'{name} said: "{reply}"')
        return _call("notify", level="info", title=f"Check-in OK: {name} is fine", body=f'Reply: "{reply}"')
