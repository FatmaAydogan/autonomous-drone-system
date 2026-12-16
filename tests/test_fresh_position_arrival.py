import unittest
from unittest.mock import patch

from navigation.arrival import has_reached_waypoint_with_fresh_position
from navigation.position import Position
from navigation.waypoint import Waypoint


class TestFreshPositionArrival(unittest.TestCase):
    def test_fresh_position_at_target_is_reached(self):
        target = Waypoint(38.0, 29.0, 10.0)

        # Record the position at a controlled local time.
        with patch("navigation.position.time.monotonic", return_value=100.0):
            position = Position(38.0, 29.0, 10.0)

        # A one-second-old position is within the two-second limit.
        with patch("navigation.position.time.monotonic", return_value=101.0):
            reached = has_reached_waypoint_with_fresh_position(
                position=position,
                target=target,
                horizontal_tolerance_m=2.0,
                altitude_tolerance_m=1.0,
                max_age_s=2.0,
            )

        self.assertIs(reached, True)

    def test_stale_position_at_target_is_not_reached(self):
        target = Waypoint(38.0, 29.0, 10.0)

        # Record the position at a controlled local time.
        with patch("navigation.position.time.monotonic", return_value=100.0):
            position = Position(38.0, 29.0, 10.0)

        # A three-second-old position exceeds the two-second limit.
        with patch("navigation.position.time.monotonic", return_value=103.0):
            reached = has_reached_waypoint_with_fresh_position(
                position=position,
                target=target,
                horizontal_tolerance_m=2.0,
                altitude_tolerance_m=1.0,
                max_age_s=2.0,
            )

        self.assertIs(reached, False)

    def test_fresh_position_far_from_target_is_not_reached(self):
        target = Waypoint(38.0, 29.0, 10.0)

        # Create a position outside the horizontal tolerance.
        with patch("navigation.position.time.monotonic", return_value=100.0):
            position = Position(38.001, 29.0, 10.0)

        # Freshness alone should not imply arrival.
        with patch("navigation.position.time.monotonic", return_value=101.0):
            reached = has_reached_waypoint_with_fresh_position(
                position=position,
                target=target,
                horizontal_tolerance_m=2.0,
                altitude_tolerance_m=1.0,
                max_age_s=2.0,
            )

        self.assertIs(reached, False)

    def test_invalid_position_type_is_rejected(self):
        # Current position must be a Position object.
        target = Waypoint(38.0, 29.0, 10.0)

        with self.assertRaises(TypeError):
            has_reached_waypoint_with_fresh_position(
                position="hello",
                target=target,
                horizontal_tolerance_m=2.0,
                altitude_tolerance_m=1.0,
                max_age_s=2.0,
            )

    def test_stale_position_does_not_hide_invalid_tolerance(self):
        target = Waypoint(38.0, 29.0, 10.0)

        # Create a position that will be stale during the check.
        with patch("navigation.position.time.monotonic", return_value=100.0):
            position = Position(38.0, 29.0, 10.0)

        # Invalid tolerance should raise an error despite stale data.
        with patch("navigation.position.time.monotonic", return_value=103.0):
            with self.assertRaises(ValueError):
                has_reached_waypoint_with_fresh_position(
                    position=position,
                    target=target,
                    horizontal_tolerance_m=-1.0,
                    altitude_tolerance_m=1.0,
                    max_age_s=2.0,
                )

    def test_position_at_age_limit_is_reached(self):
        target = Waypoint(38.0, 29.0, 10.0)

        # Record the position at a controlled time.
        with patch("navigation.position.time.monotonic", return_value=100.0):
            position = Position(38.0, 29.0, 10.0)

        # The exact age limit should be included.
        with patch("navigation.position.time.monotonic", return_value=102.0):
            reached = has_reached_waypoint_with_fresh_position(
                position=position,
                target=target,
                horizontal_tolerance_m=2.0,
                altitude_tolerance_m=1.0,
                max_age_s=2.0,
            )

        self.assertIs(reached, True)
        