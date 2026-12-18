import unittest

from navigation.waypoint import Waypoint

class TestWaypoint(unittest.TestCase):
    def test_valid_waypoint_stores_values(self):
        # A valid waypoint should store all three values correctly.
        target = Waypoint(38.0, 29.0, 10.0)

        self.assertEqual(target.latitude, 38.0)
        self.assertEqual(target.longitude, 29.0)
        self.assertEqual(target.relative_altitude_m, 10.0)
    
    def test_negative_altitude(self):
        # Negative altitude should be rejected.
        with self.assertRaises(ValueError):
            Waypoint(38.0, 29.0, -5.0)

    def test_zero_altitude(self):
        # Zero altitude should be rejected for this flight target.
        with self.assertRaises(ValueError):
            Waypoint(38.0, 29.0, 0.0)

    def test_non_numeric_altitude(self):
        # Text should be rejected as an altitude.
        with self.assertRaises(TypeError):
            Waypoint(38.0, 29.0, "hello")
    
    def test_infinite_altitude(self):
        # Infinite altitude should be rejected.
        with self.assertRaises(ValueError):
            Waypoint(38.0, 29.0,float("inf"))

    def test_nan_altitude(self):
        # An underfined numeric value should be rejected.
        with self.assertRaises(ValueError):
            Waypoint(38.0, 29.0, float("nan"))

    def test_invalid_coordinates(self):
        # Invalid coordinates should prevent waypoint creation.
        with self.assertRaises(ValueError):
            Waypoint(100.0, 29.0, 10.0)

    def test_boolean_altitude(self):
        # Boolean values should be rejected as an altitude.
        with self.assertRaises(TypeError):
            Waypoint(38.0, 29.0, True)
    
    