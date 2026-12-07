from unittest.mock import MagicMock

import pytest
from pymavlink import mavutil

from autonomy.drone_controller import DroneController


def test_preflight_requests_extended_sys_state() -> None:
    drone = DroneController()
    connection = MagicMock()
    connection.target_system = 1
    connection.target_component = 1
    connection.recv_match.return_value = None

    drone.connection = connection

    with pytest.raises(TimeoutError):
        drone.check_preflight_state(timeout=0.01)

    connection.mav.command_long_send.assert_called_once_with(
        1,
        1,
        mavutil.mavlink.MAV_CMD_SET_MESSAGE_INTERVAL,
        0,
        mavutil.mavlink.MAVLINK_MSG_ID_EXTENDED_SYS_STATE,
        500000,
        0, 0, 0, 0, 0,
    )