import json
import unittest

from home_robot_agent.agent import Agent, read_event
from home_robot_agent.home import HomeMap
from home_robot_agent.notify import MemoryNotifier
from home_robot_agent.robot.mock import MockRobot
from home_robot_agent.tools import Toolbox

from .helpers import ScriptedLLM, call


def make_agent(llm, **kwargs):
    home = HomeMap.default()
    toolbox = Toolbox(MockRobot(home), MemoryNotifier(), home)
    return Agent(llm, toolbox, **kwargs), toolbox


class AgentTests(unittest.TestCase):
    def test_tool_results_are_fed_back_to_the_planner(self):
        llm = ScriptedLLM(call("goto_zone", zone="kitchen"))
        agent, _ = make_agent(llm)
        result = agent.run("Go to the kitchen.", {"type": "test"})
        self.assertTrue(result.finished)
        tool_message = llm.seen[1][-1]
        self.assertEqual(tool_message["role"], "tool")
        self.assertEqual(json.loads(tool_message["content"]), {"ok": True, "zone": "kitchen"})

    def test_event_travels_with_the_task(self):
        llm = ScriptedLLM()
        agent, _ = make_agent(llm)
        agent.run("Do something.", {"type": "test", "zone": "kitchen"})
        self.assertEqual(read_event(llm.seen[0]), {"type": "test", "zone": "kitchen"})

    def test_mistakes_come_back_as_errors_instead_of_crashing(self):
        llm = ScriptedLLM(
            call("fly_to_the_moon"),
            call("goto_zone", zone="garden"),
            call("goto_zone"),
            call("listen", timeout_s="soon"),
        )
        agent, toolbox = make_agent(llm)
        agent.run("Try things.", {"type": "test"})
        errors = [step.result["error"] for step in toolbox.log]
        self.assertIn("unknown tool", errors[0])
        self.assertIn("unknown zone", errors[1])
        self.assertIn("bad arguments", errors[2])
        self.assertIn("bad arguments", errors[3])

    def test_wrong_alert_level_is_still_delivered(self):
        agent, toolbox = make_agent(ScriptedLLM(call("notify", level="urgent!!", title="Something")))
        agent.run("Report.", {"type": "test"})
        self.assertEqual(toolbox.alerts[0].level, "warning")

    def test_runaway_planner_is_stopped(self):
        llm = ScriptedLLM(*[call("look") for _ in range(20)])
        agent, toolbox = make_agent(llm, max_steps=3)
        result = agent.run("Look forever.", {"type": "test"})
        self.assertFalse(result.finished)
        self.assertEqual(len(toolbox.log), 3)


if __name__ == "__main__":
    unittest.main()
