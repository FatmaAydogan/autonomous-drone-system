import unittest
from unittest.mock import Mock, patch

from navigation.position import Position
from telemetry.position_decoder import decode_position


class TestPositionDecoder(unittest.TestCase):
    def test_valid_message_is_converted_to_position(self):
        # Build a sample message from the expected source.
        message = Mock()
        message.get_type.return_value = "GLOBAL_POSITION_INT"
        message.get_srcSystem.return_value = 1
        message.get_srcComponent.return_value = 1

        message.lat = 380000000
        message.lon = 290000000
        message.relative_alt = 10500

        # Control the local timestamp recorded by Position.
        with patch("navigation.position.time.monotonic", return_value=100.0):
            position = decode_position(
                message,
                expected_system=1,
                expected_component=1,
            )

        self.assertIsInstance(position, Position)
        self.assertAlmostEqual(position.latitude, 38.0)
        self.assertAlmostEqual(position.longitude, 29.0)
        self.assertAlmostEqual(position.relative_altitude_m, 10.5)
        self.assertEqual(position.received_at, 100.0)

    def test_messages_from_other_sources_are_ignored(self):
        # Check a different system and a different component separately.
        for system_id, component_id in ((2, 1), (1, 2)):
            with self.subTest(
                system_id=system_id,
                component_id=component_id,
            ):
                message = Mock()
                message.get_type.return_value = "GLOBAL_POSITION_INT"
                message.get_srcSystem.return_value = system_id
                message.get_srcComponent.return_value = component_id

                position = decode_position(
                    message,
                    expected_system=1,
                    expected_component=1,
                )

                self.assertIsNone(position)

    def test_missing_or_unrelated_messages_are_ignored(self):
        # Build a message that does not contain global position data.
        heartbeat = Mock()
        heartbeat.get_type.return_value = "HEARTBEAT"

        for message in (None, heartbeat):
            with self.subTest(message=message):
                position = decode_position(
                    message,
                    expected_system=1,
                    expected_component=1,
                )

                self.assertIsNone(position)

    def test_out_of_range_coordinates_are_rejected(self):
        # Check invalid latitude and longitude in MAVLink units.
        for latitude, longitude in (
            (1000000000, 290000000),
            (380000000, 1900000000),
        ):
            with self.subTest(latitude=latitude, longitude=longitude):
                message = Mock()
                message.get_type.return_value = "GLOBAL_POSITION_INT"
                message.get_srcSystem.return_value = 1
                message.get_srcComponent.return_value = 1
                message.lat = latitude
                message.lon = longitude
                message.relative_alt = 10000

                with self.assertRaises(ValueError):
                    decode_position(
                        message,
                        expected_system=1,
                        expected_component=1,
                    )

    def test_zero_and_negative_relative_altitudes_are_preserved(self):
        # Measured altitude may be at or below the home reference.
        for raw_altitude, expected_altitude in (
            (0, 0.0),
            (-2500, -2.5),
        ):
            with self.subTest(raw_altitude=raw_altitude):
                message = Mock()
                message.get_type.return_value = "GLOBAL_POSITION_INT"
                message.get_srcSystem.return_value = 1
                message.get_srcComponent.return_value = 1
                message.lat = 380000000
                message.lon = 290000000
                message.relative_alt = raw_altitude

                position = decode_position(
                    message,
                    expected_system=1,
                    expected_component=1,
                )

                self.assertAlmostEqual(
                    position.relative_altitude_m,
                    expected_altitude,
                )
    def test_invalid_raw_field_types_are_rejected(self):
        for field_name, invalid_value in (
            ("lat", True),
            ("lon", 29.5),
            ("relative_alt", False),
        ):
            with self.subTest(field=field_name, value=invalid_value):
                # Start with a valid message from the expected source.
                message = Mock()
                message.get_type.return_value = "GLOBAL_POSITION_INT"
                message.get_srcSystem.return_value = 1
                message.get_srcComponent.return_value = 1
                message.lat = 380_000_000
                message.lon = 290_000_000
                message.relative_alt = 10_000

                # Change only the field under test.
                setattr(message, field_name, invalid_value)

                # Check that the error identifies the invalid field.
                with self.assertRaisesRegex(
                    TypeError, f"^{field_name} must be an integer\\.$"
                ):
                    decode_position(
                        message,
                        expected_system=1,
                        expected_component=1,
                    )

    def test_missing_raw_fields_are_rejected(self):
        for field_name in ("lat", "lon", "relative_alt"):
            with self.subTest(field=field_name):
                message = Mock()
                message.get_type.return_value = "GLOBAL_POSITION_INT"
                message.get_srcSystem.return_value = 1
                message.get_srcComponent.return_value = 1
                message.lat = 380_000_000
                message.lon = 290_000_000
                message.relative_alt = 10_000

                # Delete one required field while keeping the others valid.
                delattr(message, field_name)

                with self.assertRaisesRegex(
                    ValueError,
                    f"^Missing position field: {field_name}\\.$",
                ):
                    decode_position(
                        message,
                        expected_system=1,
                        expected_component=1,
                    )