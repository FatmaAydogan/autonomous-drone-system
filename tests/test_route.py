import unittest

from navigation.route import Route
from navigation.waypoint import Waypoint

class TestRoute(unittest.TestCase):
    def test_waypoints_preserve_order(self):
        # Create a route and two flight targets.
        route = Route()
        first = Waypoint(38.0, 29.0, 10.0)
        second = Waypoint (38.1, 29.1, 15.0)

        # Add the targets in their planned order.
        route.add_waypoint(first)
        route.add_waypoint(second)

        # Check that both targets are returned in the same order.
        self.assertEqual(route.get_waypoints(), (first, second))

    def test_invalid_target_is_rejected(self):
        # Text cannot be added as a flight target.
        route = Route()

        with self.assertRaises(TypeError):
            route.add_waypoint("hello")

         # A rejected target should leave the route empty.
        self.assertEqual(route.get_waypoints(), ())
        
    def test_routers_keep_separate_targets(self):
        # Each route should keep its own targets.
        first_route = Route()
        second_route = Route()
        target = Waypoint(38.0, 29.0, 10.0)

        first_route.add_waypoint(target)

        self.assertEqual(first_route.get_waypoints(), (target,))
        self.assertEqual(second_route.get_waypoints(), ())


    def test_returned_targets_are_a_snapshot(self):
        # Previously returned targets should remain unchanged.
        route = Route()
        first = Waypoint(38.0, 29.0, 10.0)
        second = Waypoint(38.1, 29.1, 15.0)

        route.add_waypoint(first)
        saved_targets = route.get_waypoints()

        route.add_waypoint(second)

        self.assertEqual(saved_targets, (first, ))
        self.assertEqual(route.get_waypoints(), (first, second))
                      