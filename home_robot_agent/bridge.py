"""MQTT bridge: sensor messages in, robot missions out.

Sensors publish on `<prefix>/<sensor_id>`. The usual payloads of Home Assistant
and Zigbee2MQTT devices are understood: ON / true / 1, {"occupancy": true},
{"motion": true}, {"contact": false}, {"state": "ON"}.
"""

from __future__ import annotations

import json
import queue
import time
from typing import Callable

from .events import SensorEvent
from .home import HomeMap
from .llm.base import LLM
from .monitor import ActivityMonitor
from .notify import Notifier
from .robot.base import Robot
from .scenarios import Outcome, handle_alarm, handle_inactivity
from .tools import ToolStep

_ON_WORDS = {"on", "true", "1", "open", "detected"}


def is_triggered(payload: bytes | str) -> bool:
    text = payload.decode("utf-8", "replace") if isinstance(payload, bytes) else payload
    text = text.strip()
    try:
        data = json.loads(text)
    except ValueError:
        return text.lower() in _ON_WORDS
    if isinstance(data, bool):
        return data
    if isinstance(data, (int, float)):
        return data == 1
    if isinstance(data, str):
        return data.strip().lower() in _ON_WORDS
    if isinstance(data, dict):
        if data.get("occupancy") is True or data.get("motion") is True:
            return True
        if data.get("contact") is False:  # Zigbee2MQTT: contact false means the door is open
            return True
        state = data.get("state")
        return isinstance(state, str) and state.strip().lower() in _ON_WORDS
    return False


def parse_message(topic: str, payload: bytes | str, home: HomeMap, prefix: str = "home/sensors") -> SensorEvent | None:
    """A SensorEvent if the message is a known sensor being triggered, else None."""
    head = prefix.rstrip("/") + "/"
    if not topic.startswith(head):
        return None
    sensor = home.sensors.get(topic[len(head):].split("/")[0])
    if sensor is None or not is_triggered(payload):
        return None
    return SensorEvent(sensor.id, sensor.zone, sensor.kind)


class Bridge:
    """Decides what a sensor message means in the current mode.

    security: every trigger is an alarm and the robot goes to inspect it.
    care:     triggers are signs of life; the robot checks in after a long silence.
    """

    def __init__(
        self,
        home: HomeMap,
        *,
        mode: str,
        llm: LLM,
        robot: Robot,
        notifier: Notifier,
        prefix: str = "home/sensors",
        clock: Callable[[], float] = time.time,
        on_step: Callable[[ToolStep], None] | None = None,
    ) -> None:
        if mode not in ("security", "care"):
            raise ValueError(f"unknown mode {mode!r}")
        self.home = home
        self.mode = mode
        self.prefix = prefix
        self.monitor = ActivityMonitor(home.care.inactivity_minutes, clock)
        self._mission = {"llm": llm, "robot": robot, "notifier": notifier, "home": home, "on_step": on_step}

    def on_message(self, topic: str, payload: bytes | str) -> Outcome | None:
        event = parse_message(topic, payload, self.home, self.prefix)
        if event is None:
            return None
        if self.mode == "security":
            return handle_alarm(event, **self._mission)
        self.monitor.motion(event.zone)
        return None

    def tick(self) -> Outcome | None:
        """Call regularly. In care mode it starts a check-in after a long silence."""
        if self.mode != "care":
            return None
        quiet = self.monitor.check()
        if quiet is None:
            return None
        return handle_inactivity(quiet, **self._mission)


def serve(bridge: Bridge, broker: str, port: int = 1883, poll_s: float = 5.0) -> None:
    """Connect to an MQTT broker and run until interrupted."""
    try:
        import paho.mqtt.client as mqtt
    except ImportError as exc:
        raise SystemExit("The MQTT bridge needs paho-mqtt:  pip install paho-mqtt") from exc

    inbox: queue.Queue = queue.Queue()
    topic_filter = bridge.prefix.rstrip("/") + "/#"
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect = lambda c, _userdata, _flags, _reason, _properties: c.subscribe(topic_filter)
    client.on_message = lambda _client, _userdata, message: inbox.put((message.topic, message.payload))
    client.connect(broker, port)
    client.loop_start()
    print(f"Listening on {broker}:{port} {topic_filter} (mode: {bridge.mode}). Ctrl+C to stop.")
    try:
        # Messages are handled one at a time, so the robot never gets two missions at once.
        while True:
            try:
                topic, payload = inbox.get(timeout=poll_s)
            except queue.Empty:
                pass
            else:
                bridge.on_message(topic, payload)
            bridge.tick()
    except KeyboardInterrupt:
        pass
    finally:
        client.loop_stop()
        client.disconnect()
