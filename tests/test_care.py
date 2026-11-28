import unittest

from home_robot_agent.events import Inactivity
from home_robot_agent.home import HomeMap
from home_robot_agent.llm.rules import RulePlanner
from home_robot_agent.notify import MemoryNotifier
from home_robot_agent.robot.mock import MockRobot, Scene
from home_robot_agent.scenarios import handle_inactivity

from .helpers import OfflineLLM, ScriptedLLM, call

SITTING = Scene("Maria is sitting in the armchair.", ("person",))
ON_FLOOR = Scene("Maria is lying on the floor next to the bed.", ("person", "person_on_floor"))


class CareTests(unittest.TestCase):
    def check_in(self, scene=SITTING, replies=(), llm=None, battery=1.0):
        home = HomeMap.default()
        robot = MockRobot(home, world={"bedroom": scene}, replies=replies, battery=battery)
        notifier = MemoryNotifier()
        outcome = handle_inactivity(
            Inactivity("bedroom", 95), llm=llm or RulePlanner(), robot=robot, notifier=notifier, home=home,
        )
        return robot, notifier.alerts, outcome

    def test_person_who_answers_is_fine(self):
        robot, alerts, outcome = self.check_in(replies=["I'm fine, I was reading."])
        self.assertEqual([alert.level for alert in alerts], ["info"])
        self.assertIn("Maria", robot.spoken[0])
        self.assertEqual(robot.zone, "bedroom")
        self.assertFalse(outcome.safety_net)

    def test_request_for_help_is_critical(self):
        _, alerts, _ = self.check_in(replies=["I feel dizzy, I need help."])
        self.assertEqual([alert.level for alert in alerts], ["critical"])
        self.assertIn("asked for help", alerts[0].title)

    def test_no_answer_is_critical(self):
        _, alerts, _ = self.check_in(replies=[None])
        self.assertEqual([alert.level for alert in alerts], ["critical"])
        self.assertIn("No answer", alerts[0].title)

    def test_person_on_the_floor_is_critical_and_gets_reassured(self):
        robot, alerts, _ = self.check_in(scene=ON_FLOOR)
        self.assertEqual([alert.level for alert in alerts], ["critical"])
        self.assertIn("fallen", alerts[0].title)
        self.assertIn("help", robot.spoken[0])

    def test_robot_that_cannot_get_there_is_critical(self):
        _, alerts, _ = self.check_in(battery=0.0)
        self.assertEqual([alert.level for alert in alerts], ["critical"])
        self.assertIn("Could not reach", alerts[0].title)

    def test_planner_that_reports_ok_despite_no_answer_is_overruled(self):
        llm = ScriptedLLM(
            call("goto_zone", zone="bedroom"),
            call("look"),
            call("say", text="Everything OK?"),
            call("listen", timeout_s=5),
            call("notify", level="info", title="All fine"),
        )
        _, alerts, outcome = self.check_in(replies=[None], llm=llm)
        self.assertEqual([alert.level for alert in alerts], ["info", "critical"])
        self.assertIn("did not answer", alerts[1].body)
        self.assertTrue(outcome.safety_net)

    def test_planner_that_ignores_a_fall_is_overruled(self):
        llm = ScriptedLLM(call("goto_zone", zone="bedroom"), call("look"), call("notify", level="info", title="Resting"))
        _, alerts, outcome = self.check_in(scene=ON_FLOOR, llm=llm)
        self.assertEqual(alerts[-1].level, "critical")
        self.assertIn("on the floor", alerts[-1].body)
        self.assertTrue(outcome.safety_net)

    def test_offline_planner_escalates(self):
        _, alerts, outcome = self.check_in(llm=OfflineLLM())
        self.assertEqual([alert.level for alert in alerts], ["critical"])
        self.assertIn("could not be completed", alerts[0].body)
        self.assertTrue(outcome.safety_net)


if __name__ == "__main__":
    unittest.main()
