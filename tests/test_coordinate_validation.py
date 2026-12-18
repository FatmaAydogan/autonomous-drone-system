import unittest

from navigation.coordinate_validation import validate_coordinates


class TestCoordinateValidation(unittest.TestCase):
    def test_valid_coordinate(self):
        # Valid coordinates should pass without an exception.
        validate_coordinates(38.0, 29.0)

    def test_invalid_latitude(self):
        # An out-of-range latitude should raise ValueError.
        with self.assertRaises(ValueError):
            validate_coordinates(100.0, 29.0)


    def test_invalid_longitude(self):
        # An out-of-range longitude should raise ValueError.
        with self.assertRaises(ValueError):
            validate_coordinates(38.0,190.0)


    def test_non_numeric_longitude(self):
        #Text should be reject as a longitude
        with self.assertRaises(TypeError):
            validate_coordinates(38.0,"hello")

    def test_boolean_latitude(self):
        #Boolean values should be reject as a latitude.
        with self.assertRaises(TypeError):
            validate_coordinates(True,29.0)

    def test_lower_boundaries(self):
        #The minimum latitude and longitude should be accepted.
        validate_coordinates(-90.0,-180.0)

    def test_upper_boundaries(self):
        #The maximum latitude and longitude should be accepted.
        validate_coordinates(90.0,180.0)


    def test_non_finite_coordinates(self):
        # NaN and infinity should be reject in either coordinate.
        for value in(float("nan"), float("inf"), float("-inf")):
            with (
                self.subTest(value=value, field="latitude"),
                self.assertRaises(ValueError),
            ):
                validate_coordinates(value,29.0)


            with (
                self.subTest(value=value, field="longitude"),
                self.assertRaises(ValueError),
            ):
                validate_coordinates(38.0, value)

    def test_invalid_coordinate_types(self):
        # Missing values, numeric strings, and booleans are rejected.
        for value in (None, "38.0", True, False):
            with (
                self.subTest(value=value, field="latitude"),
                self.assertRaises(TypeError),
            ):
                validate_coordinates(value, 29.0)

            with (
                self.subTest(value=value, field="longitude"),
                self.assertRaises(TypeError),
            ):
                validate_coordinates(38.0, value)
