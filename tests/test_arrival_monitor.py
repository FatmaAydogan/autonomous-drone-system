import unittest
from unittest.mock import Mock, patch

from navigation.arrival_monitor import wait_until_waypoint_reached
from navigation.position import Position
from navigation.waypoint import Waypoint


class TestArrivalMonitor(unittest.TestCase):
    def test_fresh_position_at_target_completes_monitoring(self):
        connection = Mock()
        target = Waypoint(38.0, 29.0, 10.0)

        # Control the clock for both position creation and monitoring.
        with patch(
            "navigation.arrival_monitor.time.monotonic",
            return_value=100.0,
        ):
            position = Position(38.0, 29.0, 10.0)

            # Replace live position reading with a prepared measurement.
            with patch(
                "navigation.arrival_monitor.read_position",
                return_value=position,
            ) as reader:
                reached = wait_until_waypoint_reached(
                    connection=connection,
                    target=target,
                    horizontal_tolerance_m=2.0,
                    altitude_tolerance_m=1.0,
                    max_age_s=2.0,
                    timeout=30.0,
                )

        self.assertIs(reached, True)

        reader.assert_called_once_with(
            connection,
            timeout=1.0,
        )

    def test_distant_position_is_followed_by_arrival(self):
        connection = Mock()
        target = Waypoint(38.0, 29.0, 10.0)

        with patch(
            "navigation.arrival_monitor.time.monotonic",
            return_value=100.0,
        ):
            far_position = Position(38.001, 29.0, 10.0)
            target_position = Position(38.0, 29.0, 10.0)

            # Return a distant position first, then the target position.
            with patch(
                "navigation.arrival_monitor.read_position",
                side_effect=[far_position, target_position],
            ) as reader:
                reached = wait_until_waypoint_reached(
                    connection=connection,
                    target=target,
                    horizontal_tolerance_m=2.0,
                    altitude_tolerance_m=1.0,
                    max_age_s=2.0,
                    timeout=30.0,
                )

        self.assertIs(reached, True)
        self.assertEqual(reader.call_count, 2)

    def test_read_timeout_is_followed_by_arrival(self):
        connection = Mock()
        target = Waypoint(38.0, 29.0, 10.0)

        with patch(
            "navigation.arrival_monitor.time.monotonic",
            return_value=100.0,
        ):
            position = Position(38.0, 29.0, 10.0)

            # Simulate one read timeout followed by a valid position.
            with patch(
                "navigation.arrival_monitor.read_position",
                side_effect=[TimeoutError("No position yet."), position],
            ) as reader:
                reached = wait_until_waypoint_reached(
                    connection=connection,
                    target=target,
                    horizontal_tolerance_m=2.0,
                    altitude_tolerance_m=1.0,
                    max_age_s=2.0,
                    timeout=30.0,
                )

        self.assertIs(reached, True)
        self.assertEqual(reader.call_count, 2)

    def test_overall_timeout_ends_monitoring(self):
        connection = Mock()
        target = Waypoint(38.0, 29.0, 10.0)

        # Reach the overall deadline after one unsuccessful read.
        with patch(
            "navigation.arrival_monitor.time.monotonic",
            side_effect=[100.0, 100.0, 101.0],
        ):
            with patch(
                "navigation.arrival_monitor.read_position",
                side_effect=TimeoutError("No position yet."),
            ) as reader:
                with self.assertRaises(TimeoutError):
                    wait_until_waypoint_reached(
                        connection=connection,
                        target=target,
                        horizontal_tolerance_m=2.0,
                        altitude_tolerance_m=1.0,
                        max_age_s=2.0,
                        timeout=1.0,
                    )

        reader.assert_called_once_with(connection, timeout=1.0)

    def test_position_received_after_deadline_is_rejected(self):
        connection = Mock()
        target = Waypoint(38.0, 29.0, 10.0)

        with patch(
            "navigation.position.time.monotonic",
            return_value=100.0,
        ):
            position = Position(38.0, 29.0, 10.0)

        # The reader returns a position after the overall deadline.
        with patch(
            "navigation.arrival_monitor.time.monotonic",
            side_effect=[100.0, 100.0, 101.1],
        ):
            with patch(
                "navigation.arrival_monitor.read_position",
                return_value=position,
            ):
                with self.assertRaises(TimeoutError):
                    wait_until_waypoint_reached(
                        connection=connection,
                        target=target,
                        horizontal_tolerance_m=2.0,
                        altitude_tolerance_m=1.0,
                        max_age_s=2.0,
                        timeout=1.0,
                    )

    def test_stale_position_is_skipped_before_fresh_arrival(self):
        connection = Mock()
        target = Waypoint(38.0, 29.0, 10.0)

        # Create an old measurement at the target.
        with patch(
            "navigation.position.time.monotonic",
            return_value=97.0,
        ):
            stale_position = Position(38.0, 29.0, 10.0)

        with patch(
            "navigation.arrival_monitor.time.monotonic",
            return_value=100.0,
        ):
            fresh_position = Position(38.0, 29.0, 10.0)

            # Return stale data first, then a fresh measurement.
            with patch(
                "navigation.arrival_monitor.read_position",
                side_effect=[stale_position, fresh_position],
            ) as reader:
                reached = wait_until_waypoint_reached(
                    connection=connection,
                    target=target,
                    horizontal_tolerance_m=2.0,
                    altitude_tolerance_m=1.0,
                    max_age_s=2.0,
                    timeout=30.0,
                )

        self.assertIs(reached, True)
        self.assertEqual(reader.call_count, 2)

    def test_invalid_inputs_are_rejected_before_reading(self):
        connection = Mock()

        valid_arguments = {
            "connection": connection,
            "target": Waypoint(38.0, 29.0, 10.0),
            "horizontal_tolerance_m": 2.0,
            "altitude_tolerance_m": 1.0,
            "max_age_s": 2.0,
            "timeout": 30.0,
        }

        invalid_cases = [
            ("connection", None, RuntimeError),
            ("target", "hello", TypeError),
        ]

        # Check invalid types and values in all numeric parameters.
        for field in (
            "horizontal_tolerance_m",
            "altitude_tolerance_m",
            "max_age_s",
            "timeout",
        ):
            for value in (None, "2.0", True, False):
                invalid_cases.append((field, value, TypeError))

            for value in (
                0.0,
                -1.0,
                float("nan"),
                float("inf"),
                float("-inf"),
            ):
                invalid_cases.append((field, value, ValueError))

        with patch("navigation.arrival_monitor.read_position") as reader:
            for field, value, expected_error in invalid_cases:
                with self.subTest(field=field, value=value):
                    arguments = valid_arguments.copy()
                    arguments[field] = value

                    with self.assertRaises(expected_error):
                        wait_until_waypoint_reached(**arguments)

            reader.assert_not_called()

    def test_invalid_position_error_is_propagated(self):
        connection = Mock()
        target = Waypoint(38.0, 29.0, 10.0)

        with patch(
            "navigation.arrival_monitor.time.monotonic",
            return_value=100.0,
        ):
            # Simulate invalid data detected by the position reader.
            with patch(
                "navigation.arrival_monitor.read_position",
                side_effect=ValueError("Invalid position data."),
            ) as reader:
                with self.assertRaisesRegex(
                    ValueError,
                    "Invalid position data.",
                ):
                    wait_until_waypoint_reached(
                        connection=connection,
                        target=target,
                        horizontal_tolerance_m=2.0,
                        altitude_tolerance_m=1.0,
                        max_age_s=2.0,
                        timeout=30.0,
                    )

        reader.assert_called_once_with(connection, timeout=1.0)

    def test_raw_position_message_at_target_confirms_arrival(self):
        message = Mock()
        message.get_type.return_value = "GLOBAL_POSITION_INT"
        message.get_srcSystem.return_value = 1
        message.get_srcComponent.return_value = 1
        message.lat = 380_000_000
        message.lon = 290_000_000
        message.relative_alt = 10_000

        connection = Mock()
        connection.target_system = 1
        connection.target_component = 1
        connection.recv_match.side_effect = [message]

        target = Waypoint(38.0, 29.0, 10.0)

        with patch("navigation.arrival_monitor.time.monotonic", return_value=100.0):
            reached = wait_until_waypoint_reached(
                connection=connection,
                target=target,
                horizontal_tolerance_m=2.0,
                altitude_tolerance_m=1.0,
                max_age_s=2.0,
                timeout=5.0,
            )

        self.assertIs(reached, True)
        connection.recv_match.assert_called_once()
