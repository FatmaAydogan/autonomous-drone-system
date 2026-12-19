import unittest
from unittest.mock import Mock, patch

from navigation.position import Position
from telemetry.position_reader import read_position


class TestPositionReader(unittest.TestCase):
    def test_target_message_returns_position(self):
        # Build a position message from the expected source.
        message = Mock()
        message.get_type.return_value = "GLOBAL_POSITION_INT"
        message.get_srcSystem.return_value = 1
        message.get_srcComponent.return_value = 1
        message.lat = 380000000
        message.lon = 290000000
        message.relative_alt = 10500

        # Provide an existing connection with a known target.
        connection = Mock()
        connection.target_system = 1
        connection.target_component = 1
        connection.recv_match.return_value = message

        # Keep the clock fixed so the test does not depend on real time.
        with patch("telemetry.position_reader.time.monotonic", return_value=100.0):
            position = read_position(connection, timeout=5.0)

        self.assertIsInstance(position, Position)
        self.assertAlmostEqual(position.latitude, 38.0)
        self.assertAlmostEqual(position.longitude, 29.0)
        self.assertAlmostEqual(position.relative_altitude_m, 10.5)

        connection.recv_match.assert_called_once_with(
            type="GLOBAL_POSITION_INT",
            blocking=True,
            timeout=1.0,
        )

    def test_missing_position_times_out(self):
        # Simulate a connection that receives no message.
        connection = Mock()
        connection.target_system = 1
        connection.target_component = 1
        connection.recv_match.return_value = None

        # Advance the clock without making the test actually wait.
        with (
            patch(
                "telemetry.position_reader.time.monotonic",
                side_effect=[100.0, 100.0, 101.0],
            ),
            self.assertRaises(TimeoutError),
        ):
            read_position(connection, timeout=1.0)

        connection.recv_match.assert_called_once_with(
            type="GLOBAL_POSITION_INT",
            blocking=True,
            timeout=1.0,
        )

    def test_other_source_is_skipped_before_target_message(self):
        # The first message comes from another system.
        other_message = Mock()
        other_message.get_type.return_value = "GLOBAL_POSITION_INT"
        other_message.get_srcSystem.return_value = 2

        # The second message comes from the expected target.
        target_message = Mock()
        target_message.get_type.return_value = "GLOBAL_POSITION_INT"
        target_message.get_srcSystem.return_value = 1
        target_message.get_srcComponent.return_value = 1
        target_message.lat = 380000000
        target_message.lon = 290000000
        target_message.relative_alt = 10000

        connection = Mock()
        connection.target_system = 1
        connection.target_component = 1
        connection.recv_match.side_effect = [
            other_message,
            target_message,
        ]

        with patch(
            "telemetry.position_reader.time.monotonic",
            return_value=100.0,
        ):
            position = read_position(connection, timeout=5.0)

        self.assertAlmostEqual(position.latitude, 38.0)
        self.assertAlmostEqual(position.longitude, 29.0)
        self.assertAlmostEqual(position.relative_altitude_m, 10.0)
        self.assertEqual(connection.recv_match.call_count, 2)

    def test_receive_timeout_is_limited_to_remaining_time(self):
        connection = Mock()
        connection.target_system = 1
        connection.target_component = 1
        connection.recv_match.return_value = None

        # Only a quarter of a second remains before receiving.
        with (
            patch(
                "telemetry.position_reader.time.monotonic",
                side_effect=[100.0, 100.75, 101.0],
            ),
            self.assertRaises(TimeoutError),
        ):
            read_position(connection, timeout=1.0)

        connection.recv_match.assert_called_once_with(
            type="GLOBAL_POSITION_INT",
            blocking=True,
            timeout=0.25,
        )

    def test_missing_connection_is_rejected(self):
        # Reading requires an existing connection.
        with self.assertRaises(RuntimeError):
            read_position(None)

    def test_invalid_timeouts_are_rejected(self):
        connection = Mock()

        # Reject non-numeric timeout values and booleans.
        for value in (None, "5.0", True, False):
            with self.subTest(value=value), self.assertRaises(TypeError):
                read_position(connection, timeout=value)

        # Reject non-positive and non-finite timeout values.
        for value in (
            0.0,
            -1.0,
            float("nan"),
            float("inf"),
            float("-inf"),
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                read_position(connection, timeout=value)

        # Invalid inputs should be rejected before receiving messages.
        connection.recv_match.assert_not_called()

    def test_invalid_target_coordinates_raise_error(self):
        # The source is correct, but latitude is out of range.
        message = Mock()
        message.get_type.return_value = "GLOBAL_POSITION_INT"
        message.get_srcSystem.return_value = 1
        message.get_srcComponent.return_value = 1
        message.lat = 1000000000
        message.lon = 290000000
        message.relative_alt = 10000

        connection = Mock()
        connection.target_system = 1
        connection.target_component = 1
        connection.recv_match.return_value = message

        with (
            patch(
                "telemetry.position_reader.time.monotonic",
                return_value=100.0,
            ),
            self.assertRaises(ValueError),
        ):
            read_position(connection, timeout=5.0)

    def test_message_received_after_deadline_is_rejected(self):
        # Build a valid message from the expected source.
        message = Mock()
        message.get_type.return_value = "GLOBAL_POSITION_INT"
        message.get_srcSystem.return_value = 1
        message.get_srcComponent.return_value = 1
        message.lat = 380000000
        message.lon = 290000000
        message.relative_alt = 10000

        connection = Mock()
        connection.target_system = 1
        connection.target_component = 1
        connection.recv_match.return_value = message

        # Simulate a read returning after the deadline.
        with (
            patch(
                "telemetry.position_reader.time.monotonic",
                side_effect=[100.0, 100.0, 101.1],
            ),
            self.assertRaises(TimeoutError),
        ):
            read_position(connection, timeout=1.0)
