import unittest
from unittest.mock import patch

from navigation.position import Position


class TestPosition(unittest.TestCase):
    def test_position_stores_values_and_reception_time(self):
        # Control the clock to make the test repeatable.
        with patch("navigation.position.time.monotonic", return_value=100.0):
            position = Position(38.0, 29.0, 10.0)

        self.assertEqual(position.latitude, 38.0)
        self.assertEqual(position.longitude, 29.0)
        self.assertEqual(position.relative_altitude_m, 10.0)
        self.assertEqual(position.received_at, 100.0)


    def test_freshness_respects_age_limit(self):
        # Create the position at a controlled reception time.
        with patch("navigation.position.time.monotonic", return_value=100.0):
            position = Position(38.0, 29.0, 10.0)

        # Check ages below, equal to, and above the two-second limit.
        for current_time, expected in (
            (101.0, True),
            (102.0, True),
            (102.1, False),
        ):
            with (
                self.subTest(current_time=current_time),
                patch(
                    "navigation.position.time.monotonic",
                    return_value=current_time,
                ),
            ):
                self.assertIs(position.is_fresh(2.0), expected)

    def test_invalid_age_limits_are_rejected(self):
        position = Position(38.0, 29.0, 10.0)

        # Reject non-numeric limits and booleans.
        for value in (None, "2.0", True, False):
            with (
                self.subTest(value=value),
                self.assertRaises(TypeError),
            ):
                position.is_fresh(value)

        # Reject non-positive and non-finite limits.
        for value in (
            0.0,
            -1.0,
            float("nan"),
            float("inf"),
            float("-inf"),
        ):
            with (
                self.subTest(value=value),
                self.assertRaises(ValueError),
            ):
                position.is_fresh(value)

    def test_zero_and_negative_altitudes_are_accepted(self):
        # Measured altitude can be at or below the home reference.
        for altitude in (0.0, -2.0):
            with self.subTest(altitude=altitude):
                position = Position(38.0, 29.0, altitude)

                self.assertEqual(position.relative_altitude_m, altitude)

    def test_invalid_altitudes_are_rejected(self):
        # Reject non-numeric altitude values and booleans.
        for value in (None, "10.0", True, False):
            with (
                self.subTest(value=value),
                self.assertRaises(TypeError),
            ):
                Position(38.0, 29.0, value)

        # Reject NaN and infinite altitude values.
        for value in (float("nan"), float("inf"), float("-inf")):
            with (
                self.subTest(value=value),
                self.assertRaises(ValueError),
            ):
                Position(38.0, 29.0, value)

    def test_invalid_coordinates_are_rejected(self):
        # Reject out-of-range latitude and longitude values.
        for latitude, longitude in (
            (100.0, 29.0),
            (38.0, 190.0),
        ):
            with (
                self.subTest(latitude=latitude, longitude=longitude),
                self.assertRaises(ValueError),
            ):
                Position(latitude, longitude, 10.0)
