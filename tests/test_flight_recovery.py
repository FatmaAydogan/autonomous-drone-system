from unittest.mock import MagicMock, call

import pytest

from autonomy.drone_controller import DroneController


def test_recovery_does_not_repeat_land_command() -> None:
    drone = DroneController()
    drone.connection = MagicMock()

    drone.is_armed = MagicMock(return_value=True)
    drone.get_flight_mode = MagicMock(return_value="LAND")
    drone.land = MagicMock()
    drone.wait_until_landed = MagicMock(return_value=True)

    result = drone.recover_landing()

    assert result is True
    drone.land.assert_not_called()
    drone.wait_until_landed.assert_called_once()


def test_recovery_requests_land_when_armed_in_guided() -> None:
    drone = DroneController()
    drone.connection = MagicMock()

    drone.is_armed = MagicMock(return_value=True)
    drone.get_flight_mode = MagicMock(return_value="GUIDED")
    drone.land = MagicMock(return_value=True)
    drone.wait_until_landed = MagicMock(return_value=True)

    result = drone.recover_landing()

    assert result is True
    drone.land.assert_called_once()
    drone.wait_until_landed.assert_called_once_with(timeout=60.0)

def test_recovery_propagates_land_failure() -> None:
    drone = DroneController()
    drone.connection = MagicMock()

    drone.is_armed = MagicMock(return_value=True)
    drone.get_flight_mode = MagicMock(return_value="GUIDED")

    drone.land = MagicMock(
        side_effect=TimeoutError("LAND mode was not confirmed.")
    )
    drone.wait_until_landed = MagicMock()

    with pytest.raises(
        TimeoutError,
        match="LAND mode was not confirmed",
    ):
        drone.recover_landing()

    drone.land.assert_called_once()
    drone.wait_until_landed.assert_not_called()

def test_recovery_propagates_heartbeat_timeout() -> None:
    drone = DroneController()
    drone.connection = MagicMock()

    drone.is_armed = MagicMock(
        side_effect=TimeoutError("No heartbeat received.")
    )
    drone.get_flight_mode = MagicMock()
    drone.land = MagicMock()
    drone.wait_until_landed = MagicMock()

    with pytest.raises(
        TimeoutError,
        match="No heartbeat received",
    ):
        drone.recover_landing()

    drone.get_flight_mode.assert_not_called()
    drone.land.assert_not_called()
    drone.wait_until_landed.assert_not_called()


def test_recovery_does_not_confirm_landing_when_disarmed() -> None:
    drone = DroneController()
    drone.connection = MagicMock()

    drone.is_armed = MagicMock(return_value=False)
    drone.get_flight_mode = MagicMock()
    drone.land = MagicMock()
    drone.wait_until_landed = MagicMock()

    with pytest.raises(
        RuntimeError,
        match="Landing state is not confirmed",
    ):
        drone.recover_landing()

    drone.land.assert_not_called()
    drone.wait_until_landed.assert_not_called()


def test_recovery_propagates_landing_confirmation_timeout() -> None:
    drone = DroneController()
    drone.connection = MagicMock()

    drone.is_armed = MagicMock(return_value=True)
    drone.get_flight_mode = MagicMock(return_value="LAND")
    drone.land = MagicMock()
    drone.wait_until_landed = MagicMock(
        side_effect=TimeoutError("Landing could not be confirmed.")
    )

    with pytest.raises(
        TimeoutError,
        match="Landing could not be confirmed",
    ):
        drone.recover_landing()

    drone.land.assert_not_called()
    drone.wait_until_landed.assert_called_once_with(timeout=60.0)

def test_recovery_waits_for_landing_after_land_command() -> None:
    drone = DroneController()
    drone.connection = MagicMock()

    drone.is_armed = MagicMock(return_value=True)
    drone.get_flight_mode = MagicMock(return_value="GUIDED")
    drone.land = MagicMock(return_value=True)
    drone.wait_until_landed = MagicMock(return_value=True)

    call_tracker = MagicMock()
    call_tracker.attach_mock(drone.land, "land")
    call_tracker.attach_mock(drone.wait_until_landed, "wait_until_landed")

    result = drone.recover_landing()

    assert result is True
    assert call_tracker.mock_calls == [
        call.land(),
        call.wait_until_landed(timeout=60.0),
    ]