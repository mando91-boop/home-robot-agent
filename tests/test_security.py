import unittest

from home_robot_agent.events import SensorEvent
from home_robot_agent.home import HomeMap
from home_robot_agent.llm.base import Turn
from home_robot_agent.llm.rules import RulePlanner
from home_robot_agent.notify import MemoryNotifier
from home_robot_agent.robot.mock import MockRobot, Scene
from home_robot_agent.scenarios import handle_alarm

from .helpers import OfflineLLM, ScriptedLLM, call

PERSON = Scene("A person is standing by the back door.", ("person",))
PET = Scene("The cat is on the counter.", ("pet",))


class SecurityTests(unittest.TestCase):
    def alarm(self, scene=None, llm=None, battery=1.0):
        home = HomeMap.default()
        robot = MockRobot(home, world={"kitchen": scene} if scene else {}, battery=battery)
        notifier = MemoryNotifier()
        outcome = handle_alarm(
            SensorEvent("pir_kitchen", "kitchen", "motion"),
            llm=llm or RulePlanner(), robot=robot, notifier=notifier, home=home,
        )
        return robot, notifier.alerts, outcome

    def test_person_is_a_critical_alert_and_the_robot_stays(self):
        robot, alerts, outcome = self.alarm(PERSON)
        self.assertEqual([alert.level for alert in alerts], ["critical"])
        self.assertIn("back door", alerts[0].body)
        self.assertEqual(robot.zone, "kitchen")
        self.assertFalse(outcome.safety_net)
        self.assertEqual([step.name for step in outcome.steps], ["goto_zone", "look", "notify"])

    def test_pet_is_a_false_alarm_and_the_robot_goes_back_to_the_dock(self):
        robot, alerts, _ = self.alarm(PET)
        self.assertEqual([alert.level for alert in alerts], ["info"])
        self.assertIn("pet", alerts[0].title)
        self.assertEqual(robot.zone, "dock")

    def test_empty_room_is_reported_as_nothing_found(self):
        robot, alerts, _ = self.alarm()
        self.assertEqual([alert.level for alert in alerts], ["info"])
        self.assertIn("Nothing found", alerts[0].title)
        self.assertEqual(robot.zone, "dock")

    def test_robot_that_cannot_get_there_says_so(self):
        _, alerts, _ = self.alarm(PERSON, battery=0.0)
        self.assertEqual([alert.level for alert in alerts], ["warning"])
        self.assertIn("Could not reach", alerts[0].title)

    def test_planner_that_does_nothing_still_produces_a_report(self):
        _, alerts, outcome = self.alarm(PERSON, llm=ScriptedLLM(Turn(content="All good!")))
        self.assertEqual([alert.level for alert in alerts], ["warning"])
        self.assertTrue(outcome.safety_net)

    def test_planner_that_looks_but_never_reports_gets_its_observation_sent(self):
        llm = ScriptedLLM(call("goto_zone", zone="kitchen"), call("look"))
        _, alerts, outcome = self.alarm(PERSON, llm=llm)
        self.assertEqual(len(alerts), 1)
        self.assertIn("back door", alerts[0].body)
        self.assertTrue(outcome.safety_net)

    def test_offline_planner_still_produces_a_report(self):
        _, alerts, outcome = self.alarm(PERSON, llm=OfflineLLM())
        self.assertEqual([alert.level for alert in alerts], ["warning"])
        self.assertTrue(outcome.safety_net)
        self.assertIn("model offline", outcome.summary)


if __name__ == "__main__":
    unittest.main()
