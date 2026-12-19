from collections.abc import Iterator
from contextlib import ExitStack
from typing import cast
from unittest.mock import MagicMock, call, patch

import pytest

from autonomy.drone_controller import DroneController


@pytest.fixture
def recovery_setup() -> Iterator[tuple[DroneController, MagicMock]]:
    drone = DroneController()
    drone.connection = MagicMock()
    mocks = MagicMock()
    with ExitStack() as stack:
        for name in ("is_armed", "get_flight_mode", "land", "wait_until_landed"):
            stack.enter_context(patch.object(drone, name, getattr(mocks, name)))
        yield drone, mocks


def test_recovery_does_not_repeat_land_command(
    recovery_setup: tuple[DroneController, MagicMock],
) -> None:
    drone, mocks = recovery_setup

    mocks.is_armed.return_value = True
    mocks.get_flight_mode.return_value = "LAND"
    mocks.wait_until_landed.return_value = True

    result = drone.recover_landing()

    assert result is True
    mocks.land.assert_not_called()
    mocks.wait_until_landed.assert_called_once()


def test_recovery_requests_land_when_armed_in_guided(
    recovery_setup: tuple[DroneController, MagicMock],
) -> None:
    drone, mocks = recovery_setup

    mocks.is_armed.return_value = True
    mocks.get_flight_mode.return_value = "GUIDED"
    mocks.land.return_value = True
    mocks.wait_until_landed.return_value = True

    result = drone.recover_landing()

    assert result is True
    mocks.land.assert_called_once()
    mocks.wait_until_landed.assert_called_once_with(timeout=60.0)

def test_recovery_propagates_land_failure(
    recovery_setup: tuple[DroneController, MagicMock],
) -> None:
    drone, mocks = recovery_setup

    mocks.is_armed.return_value = True
    mocks.get_flight_mode.return_value = "GUIDED"

    mocks.land.side_effect = TimeoutError("LAND mode was not confirmed.")

    with pytest.raises(
        TimeoutError,
        match="LAND mode was not confirmed",
    ):
        drone.recover_landing()

    mocks.land.assert_called_once()
    mocks.wait_until_landed.assert_not_called()

def test_recovery_propagates_heartbeat_timeout(
    recovery_setup: tuple[DroneController, MagicMock],
) -> None:
    drone, mocks = recovery_setup

    mocks.is_armed.side_effect = TimeoutError("No heartbeat received.")

    with pytest.raises(
        TimeoutError,
        match="No heartbeat received",
    ):
        drone.recover_landing()

    mocks.get_flight_mode.assert_not_called()
    mocks.land.assert_not_called()
    mocks.wait_until_landed.assert_not_called()


def test_recovery_does_not_confirm_landing_when_disarmed(
    recovery_setup: tuple[DroneController, MagicMock],
) -> None:
    drone, mocks = recovery_setup

    mocks.is_armed.return_value = False

    with pytest.raises(
        RuntimeError,
        match="Landing state is not confirmed",
    ):
        drone.recover_landing()

    mocks.land.assert_not_called()
    mocks.wait_until_landed.assert_not_called()


def test_recovery_propagates_landing_confirmation_timeout(
    recovery_setup: tuple[DroneController, MagicMock],
) -> None:
    drone, mocks = recovery_setup

    mocks.is_armed.return_value = True
    mocks.get_flight_mode.return_value = "LAND"
    mocks.wait_until_landed.side_effect = TimeoutError("Landing could not be confirmed.")

    with pytest.raises(
        TimeoutError,
        match="Landing could not be confirmed",
    ):
        drone.recover_landing()

    mocks.land.assert_not_called()
    mocks.wait_until_landed.assert_called_once_with(timeout=60.0)

def test_recovery_waits_for_landing_after_land_command(
    recovery_setup: tuple[DroneController, MagicMock],
) -> None:
    drone, mocks = recovery_setup

    mocks.is_armed.return_value = True
    mocks.get_flight_mode.return_value = "GUIDED"
    mocks.land.return_value = True
    mocks.wait_until_landed.return_value = True

    call_tracker = MagicMock()
    call_tracker.attach_mock(mocks.land, "land")
    call_tracker.attach_mock(mocks.wait_until_landed, "wait_until_landed")

    result = drone.recover_landing()

    assert result is True
    assert call_tracker.mock_calls == [
        call.land(),
        call.wait_until_landed(timeout=60.0),
    ]

def test_land_rejects_unconfirmed_land_mode() -> None:
    controller = DroneController()
    controller.connection = MagicMock()

    with (
        patch.object(controller, "set_flight_mode", return_value=False) as set_mode_mock,
        pytest.raises(
            RuntimeError,
            match="LAND mode verification failed",
        ),
    ):
        controller.land()

    set_mode_mock.assert_called_once_with(
        "LAND",
        timeout=15.0,
    )


def test_recovery_retry_preserves_already_confirmed_land_mode(
    recovery_setup: tuple[DroneController, MagicMock],
) -> None:
    drone, mocks = recovery_setup
    mocks.is_armed.return_value = True
    mocks.get_flight_mode.side_effect = ["GUIDED", "LAND"]
    mocks.land.return_value = True
    mocks.wait_until_landed.side_effect = [TimeoutError("Landing timeout"), True]
    with pytest.raises(TimeoutError, match="Landing timeout"):
        drone.recover_landing()
    assert drone.recover_landing() is True
    mocks.land.assert_called_once_with()
    assert mocks.wait_until_landed.call_args_list == [
        call(timeout=60.0), call(timeout=60.0),
    ]

def test_recover_landing_rejects_unconfirmed_landing() -> None:
    controller = DroneController()
    controller.connection = MagicMock()

    with (
        patch.object(controller, "is_armed", return_value=True),
        patch.object(controller, "get_flight_mode", return_value="LAND"),
        patch.object(controller, "wait_until_landed", return_value=False),
        pytest.raises(
            RuntimeError,
            match="Landing recovery was not confirmed",
        ),
    ):
        controller.recover_landing()

    controller.connection.mav.command_long_send.assert_not_called()

@pytest.mark.parametrize(
    "invalid_timeout",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
        0,
        -1,
        True,
        False,
        None,
        "5",
    ],
)
def test_get_flight_mode_rejects_invalid_timeout(
    invalid_timeout: object,
) -> None:
    controller = DroneController()
    controller.connection = MagicMock()

    with pytest.raises(
        ValueError,
        match="Timeout must be a finite positive number",
    ):
        controller.get_flight_mode(timeout=cast(float, invalid_timeout))

    controller.connection.recv_match.assert_not_called()
