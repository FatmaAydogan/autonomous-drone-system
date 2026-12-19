"""Ownership is synchronous and must be acquired before sending any command."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock, patch

import pytest

from autonomy.drone_controller import DroneController
from telemetry.ownership import TelemetryBusyError, TelemetryOwnership


@pytest.mark.parametrize(
    "method, args",
    [
        ("connect", ()),
        ("arm", ()),
        ("disarm", ()),
        ("takeoff", (5.0,)),
        ("land", ()),
        ("recover_landing", ()),
        ("set_flight_mode", ("GUIDED",)),
        ("check_preflight_state", ()),
        ("wait_until_landed", ()),
        ("wait_until_altitude", (5.0,)),
        ("get_flight_mode", ()),
        ("is_armed", ()),
        ("verify_sitl", ()),
    ],
)
def test_observer_ownership_blocks_control_before_any_io(
    method: str, args: tuple[object, ...]
) -> None:
    drone = DroneController()
    connection = MagicMock()
    drone.connection = connection
    with drone.telemetry_access.claim("observer"), pytest.raises(TelemetryBusyError):
        getattr(drone, method)(*args)
    assert connection.mock_calls == []


def test_same_thread_controller_can_nest_but_observer_cannot() -> None:
    ownership = TelemetryOwnership()
    with (
        ownership.claim("controller"),
        ownership.claim("controller"),
        pytest.raises(TelemetryBusyError),
        ownership.claim("observer"),
    ):
        raise AssertionError("Observer must not own the controller stream.")
    with ownership.claim("observer"):
        pass


def test_other_thread_cannot_claim_even_the_same_owner_label() -> None:
    ownership = TelemetryOwnership()

    def compete() -> bool:
        with pytest.raises(TelemetryBusyError), ownership.claim("controller"):
            raise AssertionError("Concurrent ownership must fail.")
        return True

    # The executor is joined before this test ends; no worker survives the scope.
    with ThreadPoolExecutor(max_workers=1) as executor, ownership.claim("controller"):
        assert executor.submit(compete).result(timeout=2.0) is True


@pytest.mark.parametrize("error", [RuntimeError("Decoder error"), KeyboardInterrupt()])
def test_ownership_is_released_on_exception(error: BaseException) -> None:
    ownership = TelemetryOwnership()
    with pytest.raises(type(error)), ownership.claim("controller"):
        raise error
    with ownership.claim("observer"):
        pass


def test_repeated_driver_recovery_is_rejected_and_guard_is_released() -> None:
    drone = DroneController()
    drone.connection = MagicMock()

    def wait(timeout: float) -> bool:
        with pytest.raises(RuntimeError, match="already in progress"):
            drone.recover_landing()
        return True

    with (
        patch.object(drone, "is_armed", return_value=True),
        patch.object(drone, "get_flight_mode", return_value="LAND"),
        patch.object(drone, "wait_until_landed", side_effect=wait) as landed,
    ):
        assert drone.recover_landing() is True
        assert drone.recover_landing() is True
    assert landed.call_count == 2
    with drone.telemetry_access.claim("observer"):
        pass


def test_controllers_can_share_an_explicit_ownership_guard() -> None:
    ownership = TelemetryOwnership()
    first = DroneController(telemetry_access=ownership)
    second = DroneController(telemetry_access=ownership)
    with first.telemetry_access.claim("observer"), pytest.raises(TelemetryBusyError):
        second.arm()
