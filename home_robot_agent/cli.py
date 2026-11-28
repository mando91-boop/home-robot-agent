"""Command line: run a demo in the simulated home, or start the MQTT bridge."""

from __future__ import annotations

import argparse
import json

from .bridge import Bridge, serve
from .events import Inactivity, SensorEvent
from .home import HomeMap
from .llm.base import LLM
from .notify import ConsoleNotifier
from .robot.mock import MockRobot, Scene
from .scenarios import Outcome, handle_alarm, handle_inactivity
from .tools import ToolStep

SECURITY_SCENES = {
    "person": Scene("A person is standing by the back door. I do not recognise them.", ("person",)),
    "pet": Scene("The cat is on the kitchen counter. Nobody else is here.", ("pet",)),
    "empty": Scene("Nothing unusual. The room is empty and the window is closed."),
}

# scene name -> (zone, what the robot sees, what the person answers)
CARE_SCENES = {
    "ok": ("living_room", Scene("Maria is sitting in the armchair, reading.", ("person",)), ["I'm fine, thank you. I was reading."]),
    "help": ("bedroom", Scene("Maria is sitting on the edge of the bed.", ("person",)), ["I feel dizzy, I need help."]),
    "no_answer": ("living_room", Scene("Maria is lying on the sofa and is not moving.", ("person",)), [None]),
    "fall": ("bedroom", Scene("Maria is lying on the floor next to the bed.", ("person", "person_on_floor")), []),
}


def _make_llm(args: argparse.Namespace) -> LLM:
    if args.llm == "ollama":
        from .llm.ollama import OllamaLLM

        return OllamaLLM(args.model, host=args.ollama_host)
    from .llm.rules import RulePlanner

    return RulePlanner()


def _print_step(step: ToolStep) -> None:
    arguments = ", ".join(f"{key}={value!r}" for key, value in step.arguments.items())
    result = json.dumps(step.result)
    if len(result) > 110:
        result = result[:107] + "..."
    print(f"  tool   {step.name}({arguments}) -> {result}")


def _print_outcome(outcome: Outcome, robot: MockRobot) -> None:
    print(f"summary: {outcome.summary}")
    print(f"safety net used: {'yes' if outcome.safety_net else 'no'}")
    print(f"robot is now in: {robot.zone}")


def _demo(args: argparse.Namespace) -> int:
    home = HomeMap.default()
    llm = _make_llm(args)
    notifier = ConsoleNotifier()
    log = lambda message: print(f"  robot  {message}")  # noqa: E731

    if args.scenario == "security":
        scene = args.scene or "person"
        if scene not in SECURITY_SCENES:
            raise SystemExit(f"security scenes: {', '.join(SECURITY_SCENES)}")
        sensor = home.sensors["pir_kitchen"]
        robot = MockRobot(home, world={sensor.zone: SECURITY_SCENES[scene]}, step_delay=args.delay, log=log)
        print(f"event  {sensor.kind} sensor '{sensor.id}' triggered in the {sensor.zone}")
        outcome = handle_alarm(
            SensorEvent(sensor.id, sensor.zone, sensor.kind),
            llm=llm, robot=robot, notifier=notifier, home=home, on_step=_print_step,
        )
    else:
        scene = args.scene or "ok"
        if scene not in CARE_SCENES:
            raise SystemExit(f"care scenes: {', '.join(CARE_SCENES)}")
        zone, what, replies = CARE_SCENES[scene]
        robot = MockRobot(home, world={zone: what}, replies=replies, step_delay=args.delay, log=log)
        minutes = home.care.inactivity_minutes
        print(f"event  no movement for {minutes:.0f} minutes, last seen in the {zone.replace('_', ' ')}")
        outcome = handle_inactivity(
            Inactivity(zone, minutes),
            llm=llm, robot=robot, notifier=notifier, home=home, on_step=_print_step,
        )
    _print_outcome(outcome, robot)
    return 0


def _bridge(args: argparse.Namespace) -> int:
    home = HomeMap.load(args.config) if args.config else HomeMap.default()
    robot = MockRobot(home, step_delay=args.delay, log=lambda message: print(f"  robot  {message}"))
    bridge = Bridge(
        home, mode=args.mode, llm=_make_llm(args), robot=robot, notifier=ConsoleNotifier(),
        prefix=args.prefix, on_step=_print_step,
    )
    serve(bridge, args.broker, args.port)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="home_robot_agent", description=__doc__)
    planner = argparse.ArgumentParser(add_help=False)
    planner.add_argument("--llm", choices=["rules", "ollama"], default="rules", help="planner to use (default: rules, no model needed)")
    planner.add_argument("--model", default="llama3.2", help="Ollama model with tool support (default: llama3.2)")
    planner.add_argument("--ollama-host", default="http://localhost:11434")
    planner.add_argument("--delay", type=float, default=0.3, help="seconds the simulated robot takes per zone")
    commands = parser.add_subparsers(dest="command", required=True)

    demo = commands.add_parser("demo", parents=[planner], help="run one mission in the simulated home")
    demo.add_argument("scenario", choices=["security", "care"])
    demo.add_argument("--scene", help="security: person, pet, empty. care: ok, help, no_answer, fall")
    demo.set_defaults(run=_demo)

    bridge = commands.add_parser("bridge", parents=[planner], help="listen to sensors on MQTT (simulated robot)")
    bridge.add_argument("--mode", choices=["security", "care"], required=True)
    bridge.add_argument("--broker", default="localhost")
    bridge.add_argument("--port", type=int, default=1883)
    bridge.add_argument("--prefix", default="home/sensors")
    bridge.add_argument("--config", help="home map (YAML). Default: the built-in example home")
    bridge.set_defaults(run=_bridge)

    args = parser.parse_args(argv)
    return args.run(args)
