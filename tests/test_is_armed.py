import math
from unittest.mock import MagicMock

import pytest
from pymavlink import mavutil

from autonomy.drone_controller import DroneController


@pytest.mark.parametrize(
    "invalid_timeout",
    [0, -5, math.nan, math.inf, -math.inf],
)
def test_is_armed_rejects_invalid_timeout(invalid_timeout: float) -> None:
    drone = DroneController()
    drone.connection = MagicMock()

    with pytest.raises(ValueError):
        drone.is_armed(timeout=invalid_timeout)

def test_is_armed_raises_timeout_without_heartbeat() -> None:
    drone = DroneController()
    drone.connection = MagicMock()
    drone.connection.recv_match.return_value = None

    with pytest.raises(TimeoutError, match="No heartbeat received"):
        drone.is_armed(timeout=0.01)

#If is_armed() is called while the drone is not connected
def test_is_armed_raises_error_without_connection() -> None:
    drone = DroneController()
    drone.connection = None

    with pytest.raises(
        RuntimeError,
        match="Drone is not connected"
    ):
        drone.is_armed()


def test_is_armed_ignores_heartbeat_from_another_system() -> None:
    drone = DroneController()
    drone.connection = MagicMock()

    drone.connection.target_system = 1
    drone.connection.target_component = 1

    heartbeat = MagicMock()
    heartbeat.get_srcSystem.return_value = 2
    heartbeat.get_srcComponent.return_value = 1

    drone.connection.recv_match.return_value = heartbeat

    with pytest.raises(TimeoutError, match="No heartbeat received"):
        drone.is_armed(timeout=0.01)


@pytest.mark.parametrize(
    ("base_mode", "expected_armed"),
    [
        (mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED, True),
        (0, False),
    ],
)
def test_is_armed_returns_correct_state(
    base_mode: int,
    expected_armed: bool,
) -> None:
    drone = DroneController()
    drone.connection = MagicMock()

    drone.connection.target_system = 1
    drone.connection.target_component = 1

    heartbeat = MagicMock()
    heartbeat.get_srcSystem.return_value = 1
    heartbeat.get_srcComponent.return_value = 1
    heartbeat.base_mode = base_mode

    drone.connection.recv_match.return_value = heartbeat

    assert drone.is_armed(timeout=0.1) is expected_armed

def test_is_armed_rejects_missing_base_mode() -> None:
    drone = DroneController()
    drone.connection = MagicMock()

    drone.connection.target_system = 1
    drone.connection.target_component = 1

    heartbeat = MagicMock()
    heartbeat.get_srcSystem.return_value = 1
    heartbeat.get_srcComponent.return_value = 1
    heartbeat.base_mode = None

    drone.connection.recv_match.return_value = heartbeat

    with pytest.raises(ValueError, match="Invalid HEARTBEAT base_mode"):
        drone.is_armed(timeout=0.1)



@pytest.mark.parametrize(
    "invalid_base_mode",
    ["ARMED", True, 128.5, [], {}],
)
def test_is_armed_rejects_invalid_base_mode(
    invalid_base_mode: object,
) -> None:
    drone = DroneController()
    drone.connection = MagicMock()

    drone.connection.target_system = 1
    drone.connection.target_component = 1

    heartbeat = MagicMock()
    heartbeat.get_srcSystem.return_value = 1
    heartbeat.get_srcComponent.return_value = 1
    heartbeat.base_mode = invalid_base_mode

    drone.connection.recv_match.return_value = heartbeat

    with pytest.raises(
        ValueError,
        match="Invalid HEARTBEAT base_mode",
    ):
        drone.is_armed(timeout=0.1)



def test_is_armed_ignores_heartbeat_from_another_component() -> None:
    drone = DroneController()
    drone.connection = MagicMock()

    drone.connection.target_system = 1
    drone.connection.target_component = 1

    heartbeat = MagicMock()
    heartbeat.get_srcSystem.return_value = 1
    heartbeat.get_srcComponent.return_value = 2
    heartbeat.base_mode = mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED

    drone.connection.recv_match.return_value = heartbeat

    with pytest.raises(TimeoutError, match="No heartbeat received"):
        drone.is_armed(timeout=0.01)


@pytest.mark.parametrize(
    "invalid_base_mode",
    [-1, 256, 1000],
)
def test_is_armed_rejects_out_of_range_base_mode(
    invalid_base_mode: int,
) -> None:
    drone = DroneController()
    drone.connection = MagicMock()

    drone.connection.target_system = 1
    drone.connection.target_component = 1

    heartbeat = MagicMock()
    heartbeat.get_srcSystem.return_value = 1
    heartbeat.get_srcComponent.return_value = 1
    heartbeat.base_mode = invalid_base_mode

    drone.connection.recv_match.return_value = heartbeat

    with pytest.raises(
        ValueError,
        match="Invalid HEARTBEAT base_mode",
    ):
        drone.is_armed(timeout=0.1)


def test_is_armed_respects_receive_timeout() -> None:
    drone = DroneController()
    drone.connection = MagicMock()
    drone.connection.recv_match.return_value = None

    with pytest.raises(TimeoutError):
        drone.is_armed(timeout=0.1)

    receive_timeout = drone.connection.recv_match.call_args.kwargs["timeout"]

    assert 0 < receive_timeout <= 0.1