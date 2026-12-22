import math
from unittest.mock import MagicMock, patch

import pytest
from pymavlink import mavutil

from autonomy.drone_controller import DroneController


def test_mode_change_fails_without_confirmation() -> None:
    drone = DroneController()
    drone.connection = MagicMock()

    drone.connection.target_system = 1
    drone.connection.mode_mapping.return_value = {
        "GUIDED": 4,
        "LAND": 9,
    }

    drone.connection.recv_match.return_value = None

    with pytest.raises(
        TimeoutError,
        match="Flight mode change to LAND was not confirmed",
    ):
        drone.set_flight_mode("LAND", timeout=0.01)

    drone.connection.mav.set_mode_send.assert_called_once()


def test_mode_change_respects_receive_timeout() -> None:
    drone = DroneController()
    drone.connection = MagicMock()

    drone.connection.target_system = 1
    drone.connection.mode_mapping.return_value = {
        "GUIDED": 4,
        "LAND": 9,
    }

    drone.connection.recv_match.return_value = None

    with pytest.raises(TimeoutError):
        drone.set_flight_mode("LAND", timeout=0.1)

    receive_timeout = drone.connection.recv_match.call_args.kwargs["timeout"]

    assert 0 < receive_timeout <= 0.1


def test_mode_change_succeeds_after_confirmation() -> None:
    drone = DroneController()
    drone.connection = MagicMock()

    drone.connection.target_system = 1
    drone.connection.target_component = 1
    drone.connection.mode_mapping.return_value = {"LAND": 9}

    heartbeat = MagicMock()
    heartbeat.get_srcSystem.return_value = 1
    heartbeat.get_srcComponent.return_value = 1
    heartbeat.base_mode = mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED
    heartbeat.custom_mode = 9

    drone.connection.recv_match.return_value = heartbeat

    with patch(
        "autonomy.drone_controller.mavutil.mode_string_v10",
        return_value="LAND",
    ):
        result = drone.set_flight_mode("LAND", timeout=0.1)

    assert result is True
    drone.connection.mav.set_mode_send.assert_called_once_with(
        1,
        mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED,
        9,
    )

def test_mode_change_ignores_other_system_heartbeat() -> None:
    drone = DroneController()
    drone.connection = MagicMock()

    drone.connection.target_system = 1
    drone.connection.target_component = 1
    drone.connection.mode_mapping.return_value = {"LAND": 9}

    heartbeat = MagicMock()
    heartbeat.get_srcSystem.return_value = 2
    heartbeat.get_srcComponent.return_value = 1

    drone.connection.recv_match.return_value = heartbeat

    with (
        patch(
            "autonomy.drone_controller.mavutil.mode_string_v10",
            return_value="LAND",
        ) as mode_parser,
        pytest.raises(
            TimeoutError,
            match="Flight mode change to LAND was not confirmed",
            ),
        ):
            drone.set_flight_mode("LAND", timeout=0.01)

    mode_parser.assert_not_called()


def test_mode_change_ignores_other_component_heartbeat() -> None:
    drone = DroneController()
    drone.connection = MagicMock()

    drone.connection.target_system = 1
    drone.connection.target_component = 1
    drone.connection.mode_mapping.return_value = {"LAND": 9}

    heartbeat = MagicMock()
    heartbeat.get_srcSystem.return_value = 1
    heartbeat.get_srcComponent.return_value = 2

    drone.connection.recv_match.return_value = heartbeat

    with (
        patch(
        "autonomy.drone_controller.mavutil.mode_string_v10",
        return_value="LAND",
    ) as mode_parser,
    pytest.raises(
            TimeoutError,
            match="Flight mode change to LAND was not confirmed",
        ),
    ):
            drone.set_flight_mode("LAND", timeout=0.01)

    mode_parser.assert_not_called()

@pytest.mark.parametrize(
    "invalid_timeout",
    [0, -5, math.nan, math.inf, -math.inf],
)
def test_mode_change_rejects_invalid_timeout(
    invalid_timeout: float,
) -> None:
    drone = DroneController()
    drone.connection = MagicMock()
    drone.connection.mode_mapping.return_value = {"LAND": 9}

    with pytest.raises(
        ValueError,
        match="Timeout",
    ):
        drone.set_flight_mode("LAND", timeout=invalid_timeout)

    drone.connection.mav.set_mode_send.assert_not_called()
