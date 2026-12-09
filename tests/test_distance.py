import unittest

from navigation.distance import horizontal_distance_m


class TestDistance(unittest.TestCase):
    def test_same_position_has_zero_distance(self):
        # Identical positions should have zero distance.
        distance = horizontal_distance_m(38.0, 29.0, 38.0, 29.0)

        self.assertAlmostEqual(distance, 0.0, places=6)

    def test_one_degree_on_equator(self):
        # One degree along the equator is approximately 111.195 km.
        distance = horizontal_distance_m(0.0, 0.0, 0.0, 1.0)

        self.assertAlmostEqual(distance, 111_194.927, delta=0.01)

    def test_distance_across_antimeridian(self):
        # Positions across the 180-degree boundary are close together.
        distance = horizontal_distance_m(0.0, 179.9, 0.0, -179.9)

        self.assertAlmostEqual(distance, 22_238.985, delta=0.01)
    
    def test_invalid_coordinates_are_rejected(self):
        # Both starting and target positions must be valid.
        invalid_positions = (
            (100.0, 29.0, 38.0, 29.0),
            (38.0, 190.0, 38.0, 29.0),
            (38.0, 29.0, 100.0, 29.0),
            (38.0, 29.0, 38.0, 190.0),
        )

        for coordinates in invalid_positions:
            with self.subTest(coordinates=coordinates):
                with self.assertRaises(ValueError):
                    horizontal_distance_m(*coordinates)
                    