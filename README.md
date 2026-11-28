# home-robot-agent

A local AI agent that sends a home robot where something is happening: to take
a close look when a sensor raises an alarm, and to check on a person who has
not moved for a while.

Everything runs on your own machine. The robot is behind a small interface, so
the same agent works with the simulated robot included here and, later, with a
real one. The first real target is the Mondo Robotics **Beni**, as soon as its
SDK is available.

> Early prototype. It runs today in a simulated home. It has not driven a real
> robot yet.

## The two missions

**Alarm inspection.** A motion or door sensor triggers. The robot goes to that
room, looks, and the owner gets a short report: a person who should not be
there, a pet, or nothing. Fewer false alarms, and a second look at the spots
fixed cameras cannot see.

**Check-in.** Nobody has moved for a long time. The robot goes to where the
person was last seen, asks if everything is OK and listens. A caregiver is
alerted if the person asks for help, does not answer, or is on the floor.

## How it works

```mermaid
flowchart LR
    S[Home sensors] -->|MQTT| B[Bridge]
    B -->|event| A[Agent]
    P[Planner<br/>rules or local LLM] <--> A
    A -->|tool calls| R[Robot interface]
    R --> M[MockRobot<br/>simulated home]
    R -.-> X[BeniRobot<br/>waiting for the SDK]
    A -->|notify| N[Owner / caregiver]
    A --> G[Safety net]
    G -->|alert| N
```

Three choices shape the code:

1. **Local first.** The planner is either a set of fixed rules or a model
   running in [Ollama](https://ollama.com) on your own computer. No camera
   frame or conversation has to leave the home.
2. **The planner decides how, the code decides what must happen.** The planner
   picks the tool calls (`goto_zone`, `look`, `say`, `listen`, `notify`). When
   the mission ends, plain code checks the result: somebody is always told, and
   what the robot actually saw and heard outranks what the planner concluded.
   A model that reports "all fine" after an unanswered check-in is overruled.
3. **Hardware behind one interface.** A robot backend implements five methods
   (`robot/base.py`). Swapping the simulated robot for a real one does not
   touch the agent, the missions or the tests.

## Try it

Needs Python 3.10+ and PyYAML. No robot, no model and no broker required.

```bash
pip install -e .

python -m home_robot_agent demo security --scene person
python -m home_robot_agent demo security --scene pet
python -m home_robot_agent demo care --scene ok
python -m home_robot_agent demo care --scene no_answer
python -m home_robot_agent demo care --scene fall
```

Example (`demo care --scene no_answer`):

```text
event  no movement for 90 minutes, last seen in the living room
  robot  dock -> hallway
  robot  hallway -> living_room
  tool   goto_zone(zone='living_room') -> {"ok": true, "zone": "living_room"}
  tool   look() -> {"ok": true, "zone": "living_room", "description": "Maria is lying on the sofa and is not moving.", ...
  robot  says: "Hi Maria, I haven't seen you for a while. Is everything OK?"
  tool   say(text="Hi Maria, I haven't seen you for a while. Is everything OK?") -> {"ok": true}
  robot  hears: nothing
  tool   listen(timeout_s=20) -> {"ok": true, "heard": null}
  ALERT  [CRITICAL] No answer from Maria - No movement for 90 minutes and no reply to the check-in in the living room.
```

To let a local model plan instead of the rules, use a model with tool support:

```bash
ollama pull llama3.2
python -m home_robot_agent demo security --scene person --llm ollama --model llama3.2
```

Run the tests with `python -m unittest`.

## Your own sensors

Describe your home in `config/home.yaml` (start from
[`config/home.example.yaml`](config/home.example.yaml)): the zones, how they
connect, and which sensor is in which zone. Sensors publish on MQTT as
`home/sensors/<sensor id>`; the usual Home Assistant and Zigbee2MQTT payloads
are understood (`ON`, `{"occupancy": true}`, `{"contact": false}`, ...).

```bash
pip install -e ".[mqtt]"
python -m home_robot_agent bridge --mode security --config config/home.yaml --broker localhost
python -m home_robot_agent bridge --mode care --config config/home.yaml --broker localhost
```

In `security` mode every trigger is an alarm to inspect. In `care` mode
triggers are signs of life, and the robot checks in after a long silence.

## Status

| Part | State |
|---|---|
| Robot interface and simulated robot | Works, tested |
| Rule planner (no model needed) | Works, tested |
| Alarm inspection and check-in, with safety net | Works, tested |
| Ollama planner | Client tested against a stub server and a live Ollama round trip. Not yet validated with a tool-capable model driving a full mission |
| MQTT bridge | Message parsing and mode logic tested. Connection to a live broker not tested yet |
| Beni backend | Placeholder, waiting for the official SDK |

## Roadmap

- Beni backend on the official SDK: navigation, camera, speech, telemetry.
- `look()` on real camera frames, described by a local vision model.
- Local speech-to-text for `listen()`.
- Night hours and daily routines in the inactivity monitor.
- Search room by room when the person is not where they were last seen.
- Home Assistant notifications (phone push, snapshots).

## Limits

This is an experiment. It is not a medical device and not a certified alarm
system, and it must not be the only thing a person's safety depends on. Use it
with the informed consent of the people who live in the home.

## License

MIT
