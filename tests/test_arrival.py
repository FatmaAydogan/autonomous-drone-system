import unittest
from unittest.mock import patch

from navigation.arrival import has_reached_waypoint
from navigation.waypoint import Waypoint


class TestArrival(unittest.TestCase):
    def test_exact_target_is_reached(self):
        # Matching coordinates and altitude should satisfy both tolerances.
        target = Waypoint(38.0, 29.0, 10.0)

        reached = has_reached_waypoint(
            latitude=38.0,
            longitude=29.0,
            relative_altitude_m=10.0,
            target=target,
            horizontal_tolerance_m=2.0,
            altitude_tolerance_m=1.0,
        )

        self.assertIs(reached, True)

    def test_excessive_altitude_difference_is_not_reached(self):
        # Matching coordinates alone are not enough to reach the target.
        target = Waypoint(38.0, 29.0, 10.0)

        for current_altitude in (8.0, 12.0):
            with self.subTest(current_altitude=current_altitude):
                reached = has_reached_waypoint(
                    latitude=38.0,
                    longitude=29.0,
                    relative_altitude_m=current_altitude,
                    target=target,
                    horizontal_tolerance_m=2.0,
                    altitude_tolerance_m=1.0,
                )

                self.assertIs(reached, False) 

    def test_excessive_horizontal_distance_is_not_reached(self):
        # Matching altitude alone is not enough to reach the target.
        target = Waypoint(38.0, 29.0, 10.0)

        reached = has_reached_waypoint(
            latitude=38.001,
            longitude=29.0,
            relative_altitude_m=10.0,
            target=target,
            horizontal_tolerance_m=2.0,
            altitude_tolerance_m=1.0,
        )

        self.assertIs(reached, False)

    def test_altitude_tolerance_boundaries_are_reached(self):
        # Altitude differences equal to the tolerance should be accepted.
        target = Waypoint(38.0, 29.0, 10.0)

        for current_altitude in (9.0, 11.0):
            with self.subTest(current_altitude=current_altitude):
                reached = has_reached_waypoint(
                    latitude=38.0,
                    longitude=29.0,
                    relative_altitude_m=current_altitude,
                    target=target,
                    horizontal_tolerance_m=2.0,
                    altitude_tolerance_m=1.0,
                )

                self.assertIs(reached, True)

    def test_invalid_target_is_rejected(self):
        # The target must be a Waypoint object.
        with self.assertRaises(TypeError):
            has_reached_waypoint(
                latitude=38.0,
                longitude=29.0,
                relative_altitude_m=10.0,
                target="hello",
                horizontal_tolerance_m=2.0,
                altitude_tolerance_m=1.0,
            )
    
    def test_invalid_current_altitude_is_rejected(self):
        # Reject non-numeric values and booleans.
        for value in (None, "10.0", True, False):
            with self.subTest(value=value):
                with self.assertRaises(TypeError):
                    has_reached_waypoint(
                        38.0, 29.0, value,
                        Waypoint(38.0, 29.0, 10.0),
                        2.0, 1.0,
                    )

        # Reject NaN and infinite altitude values.
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    has_reached_waypoint(
                        38.0, 29.0, value,
                        Waypoint(38.0, 29.0, 10.0),
                        2.0, 1.0,
                    )
    
    def test_invalid_tolerances_are_rejected(self):
        target = Waypoint(38.0, 29.0, 10.0)

        invalid_values = (
            (None, TypeError),
            ("2.0", TypeError),
            (True, TypeError),
            (False, TypeError),
            (0.0, ValueError),
            (-1.0, ValueError),
            (float("nan"), ValueError),
            (float("inf"), ValueError),
            (float("-inf"), ValueError),
        )

        # Check invalid values in both tolerance fields.
        for value, expected_error in invalid_values:
            for field in (
                "horizontal_tolerance_m",
                "altitude_tolerance_m",
            ):
                with self.subTest(value=value, field=field):
                    tolerances = {
                        "horizontal_tolerance_m": 2.0,
                        "altitude_tolerance_m": 1.0,
                    }
                    tolerances[field] = value

                    with self.assertRaises(expected_error):
                        has_reached_waypoint(
                            38.0, 29.0, 10.0, target,
                            **tolerances,
                        )

    def test_invalid_current_coordinates_are_rejected(self):
        target = Waypoint(38.0, 29.0, 10.0)

        # Check invalid latitude and longitude values.
        for latitude, longitude in (
            (100.0, 29.0),
            (38.0, 190.0),
        ):
            with self.subTest(latitude=latitude, longitude=longitude):
                with self.assertRaises(ValueError):
                    has_reached_waypoint(
                        latitude=latitude,
                        longitude=longitude,
                        relative_altitude_m=10.0,
                        target=target,
                        horizontal_tolerance_m=2.0,
                        altitude_tolerance_m=1.0,
                    )

    def test_position_within_both_tolerances_is_reached(self):
        # Small horizontal and altitude differences should be accepted.
        target = Waypoint(38.0, 29.0, 10.0)

        reached = has_reached_waypoint(
            latitude=38.00001,
            longitude=29.0,
            relative_altitude_m=10.5,
            target=target,
            horizontal_tolerance_m=2.0,
            altitude_tolerance_m=1.0,
        )

        self.assertIs(reached, True)

    def test_horizontal_distance_at_tolerance_is_reached(self):
        target = Waypoint(38.0, 29.0, 10.0)

        # Set the horizontal distance to exactly the tolerance.
        with patch("navigation.arrival.horizontal_distance_m", return_value=2.0):
            reached = has_reached_waypoint(
                latitude=38.0,
                longitude=29.0,
                relative_altitude_m=10.0,
                target=target,
                horizontal_tolerance_m=2.0,
                altitude_tolerance_m=1.0,
            )

        self.assertIs(reached, True)
        