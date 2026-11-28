import unittest

from home_robot_agent.bridge import Bridge, is_triggered, parse_message
from home_robot_agent.events import SensorEvent
from home_robot_agent.home import HomeMap
from home_robot_agent.llm.rules import RulePlanner
from home_robot_agent.notify import MemoryNotifier
from home_robot_agent.robot.mock import MockRobot, Scene


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def advance(self, minutes):
        self.now += minutes * 60


def make_bridge(mode, world=None, replies=()):
    home = HomeMap.default()
    clock = Clock()
    robot = MockRobot(home, world=world, replies=replies)
    notifier = MemoryNotifier()
    bridge = Bridge(home, mode=mode, llm=RulePlanner(), robot=robot, notifier=notifier, clock=clock)
    return bridge, robot, notifier, clock


class PayloadTests(unittest.TestCase):
    def test_triggered_payloads(self):
        for payload in ["ON", b"on", "true", "1", '"ON"', '{"occupancy": true}', '{"motion": true}',
                        '{"contact": false}', '{"state": "ON"}', b'{"occupancy": true, "battery": 90}']:
            self.assertTrue(is_triggered(payload), payload)

    def test_idle_payloads(self):
        for payload in ["OFF", "false", "0", "", "garbage", '{"occupancy": false}', '{"contact": true}',
                        '{"state": "OFF"}', '{"battery": 90}', "[1, 2]", "null"]:
            self.assertFalse(is_triggered(payload), payload)

    def test_only_known_sensors_under_the_prefix_count(self):
        home = HomeMap.default()
        self.assertEqual(
            parse_message("home/sensors/pir_kitchen", "ON", home),
            SensorEvent("pir_kitchen", "kitchen", "motion"),
        )
        self.assertEqual(
            parse_message("home/sensors/door_front/state", '{"contact": false}', home),
            SensorEvent("door_front", "hallway", "contact"),
        )
        self.assertIsNone(parse_message("home/sensors/unknown", "ON", home))
        self.assertIsNone(parse_message("other/pir_kitchen", "ON", home))
        self.assertIsNone(parse_message("home/sensors/pir_kitchen", "OFF", home))


class BridgeTests(unittest.TestCase):
    def test_security_mode_sends_the_robot_to_the_alarm(self):
        bridge, robot, notifier, _ = make_bridge("security", world={"kitchen": Scene("A stranger.", ("person",))})
        outcome = bridge.on_message("home/sensors/pir_kitchen", "ON")
        self.assertIsNotNone(outcome)
        self.assertEqual(robot.zone, "kitchen")
        self.assertEqual([alert.level for alert in notifier.alerts], ["critical"])
        self.assertIsNone(bridge.tick())

    def test_care_mode_checks_in_once_after_a_long_silence(self):
        bridge, robot, notifier, clock = make_bridge("care", replies=["I'm fine."])
        self.assertIsNone(bridge.tick())  # nobody seen yet
        self.assertIsNone(bridge.on_message("home/sensors/pir_bedroom", "ON"))
        clock.advance(30)
        self.assertIsNone(bridge.tick())
        clock.advance(61)
        outcome = bridge.tick()
        self.assertIsNotNone(outcome)
        self.assertEqual(robot.zone, "bedroom")
        self.assertEqual([alert.level for alert in notifier.alerts], ["info"])
        clock.advance(120)
        self.assertIsNone(bridge.tick())  # one check-in per quiet period

    def test_care_mode_movement_resets_the_timer(self):
        bridge, _, _, clock = make_bridge("care")
        bridge.on_message("home/sensors/pir_bedroom", "ON")
        clock.advance(80)
        bridge.on_message("home/sensors/pir_kitchen", "ON")
        clock.advance(80)
        self.assertIsNone(bridge.tick())

    def test_unknown_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            make_bridge("party")


if __name__ == "__main__":
    unittest.main()
