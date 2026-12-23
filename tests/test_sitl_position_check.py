import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import MagicMock, patch

from navigation.position import Position
from simulation import check_sitl_position as check


class TestSitlPositionCheck(unittest.TestCase):
    def setUp(self):
        self.connection = MagicMock()
        heartbeat = self.connection.wait_heartbeat.return_value
        heartbeat.get_srcSystem.return_value = 1
        heartbeat.get_srcComponent.return_value = 2

    def test_success_uses_shared_address_and_closes_connection(self):
        position = Position(38.0, 29.0, 10.0)

        with (
            patch.object(
                check.mavutil,
                "mavlink_connection",
                return_value=self.connection,
            ) as connect,
            patch.object(check, "read_position", return_value=position) as read,
            redirect_stdout(StringIO()) as output,
        ):
            check.main()

        connect.assert_called_once_with(check.SITL_CONNECTION_STRING)
        self.connection.wait_heartbeat.assert_called_once_with(timeout=15)
        self.assertEqual(self.connection.target_system, 1)
        self.assertEqual(self.connection.target_component, 2)
        read.assert_called_once_with(self.connection, timeout=5.0)
        self.assertIn("Position type: Position", output.getvalue())
        self.connection.close.assert_called_once()

    def test_missing_heartbeat_closes_connection_without_reading_position(self):
        self.connection.wait_heartbeat.return_value = None

        with (
            patch.object(
                check.mavutil,
                "mavlink_connection",
                return_value=self.connection,
            ),
            patch.object(check, "read_position") as read,
        ):
            with self.assertRaisesRegex(
                TimeoutError, "No heartbeat received from SITL"
            ):
                check.main()

        read.assert_not_called()
        self.connection.close.assert_called_once()

    def test_position_timeout_closes_connection(self):
        with (
            patch.object(
                check.mavutil,
                "mavlink_connection",
                return_value=self.connection,
            ),
            patch.object(
                check,
                "read_position",
                side_effect=TimeoutError("Position timed out"),
            ) as read,
        ):
            with self.assertRaisesRegex(TimeoutError, "Position timed out"):
                check.main()

        read.assert_called_once_with(self.connection, timeout=5.0)
        self.connection.close.assert_called_once()