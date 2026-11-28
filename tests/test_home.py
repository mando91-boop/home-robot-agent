import unittest
from pathlib import Path

from home_robot_agent.home import HomeMap
from home_robot_agent.robot.mock import MockRobot, Scene

EXAMPLE = Path(__file__).resolve().parent.parent / "config" / "home.example.yaml"


class HomeMapTests(unittest.TestCase):
    def test_path_goes_through_connecting_zones(self):
        home = HomeMap.default()
        self.assertEqual(home.path("dock", "bathroom"), ["dock", "hallway", "bedroom", "bathroom"])
        self.assertEqual(home.path("kitchen", "kitchen"), ["kitchen"])

    def test_connections_work_both_ways(self):
        home = HomeMap.default()
        self.assertEqual(home.path("bathroom", "dock"), ["bathroom", "bedroom", "hallway", "dock"])

    def test_no_path_to_unknown_or_isolated_zone(self):
        home = HomeMap(zones={"dock": set(), "attic": set()})
        self.assertIsNone(home.path("dock", "attic"))
        self.assertIsNone(home.path("dock", "garden"))

    def test_bad_maps_are_rejected(self):
        with self.assertRaises(ValueError):
            HomeMap.from_dict({"zones": {"dock": ["nowhere"]}})
        with self.assertRaises(ValueError):
            HomeMap.from_dict({"zones": {"dock": []}, "sensors": {"pir": {"zone": "garden"}}})
        with self.assertRaises(ValueError):
            HomeMap.from_dict({"zones": {"hallway": []}})  # no dock

    def test_example_config_matches_built_in_home(self):
        self.assertEqual(HomeMap.load(EXAMPLE), HomeMap.default())


class MockRobotTests(unittest.TestCase):
    def test_moves_zone_by_zone_and_uses_battery(self):
        robot = MockRobot(HomeMap.default())
        self.assertTrue(robot.goto_zone("kitchen"))
        self.assertEqual(robot.trail, ["dock", "hallway", "kitchen"])
        self.assertEqual(robot.status().zone, "kitchen")
        self.assertLess(robot.status().battery, 1.0)

    def test_refuses_unknown_zone_and_stops_without_battery(self):
        self.assertFalse(MockRobot(HomeMap.default()).goto_zone("garden"))
        flat = MockRobot(HomeMap.default(), battery=0.0)
        self.assertFalse(flat.goto_zone("kitchen"))
        self.assertEqual(flat.zone, "dock")

    def test_sees_the_scene_of_its_zone_and_hears_scripted_replies(self):
        robot = MockRobot(
            HomeMap.default(),
            world={"kitchen": Scene("The cat is on the counter.", ("pet",))},
            replies=["hello"],
        )
        self.assertEqual(robot.look().labels, ())
        robot.goto_zone("kitchen")
        self.assertEqual(robot.look().labels, ("pet",))
        self.assertEqual(robot.listen(), "hello")
        self.assertIsNone(robot.listen())


if __name__ == "__main__":
    unittest.main()
