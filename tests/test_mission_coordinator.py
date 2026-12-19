from typing import cast
from unittest.mock import MagicMock, patch

import pytest

from autonomy.mission_coordinator import MissionCoordinator
from autonomy.mission_manager import MissionManager, MissionState


def test_successful_mission_preparation() -> None:
    manager = MissionManager()
    controller = MagicMock()

    controller.connect.return_value = True
    controller.verify_sitl.return_value = True
    controller.check_preflight_state.return_value = True

    coordinator = MissionCoordinator(manager, controller)

    result = coordinator.prepare_mission()

    assert result is MissionState.READY
    assert manager.state is MissionState.READY

    controller.connect.assert_called_once()
    controller.verify_sitl.assert_called_once()
    controller.check_preflight_state.assert_called_once()


@pytest.mark.parametrize(
    "failed_method",
    [
        "connect",
        "verify_sitl",
        "check_preflight_state",
    ],
)
def test_preparation_failure(
    failed_method: str,
) -> None:
    manager = MissionManager()
    controller = MagicMock()

    controller.connect.return_value = True
    controller.verify_sitl.return_value = True
    controller.check_preflight_state.return_value = True

    getattr(controller, failed_method).side_effect = RuntimeError(
        "Simulated preflight failure"
    )

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(RuntimeError):
        coordinator.prepare_mission()

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason == "Simulated preflight failure"

def test_preparation_accepts_successful_connect_without_return_value() -> None:
    manager = MissionManager()
    controller = MagicMock()

    controller.connect.return_value = None
    controller.verify_sitl.return_value = True
    controller.check_preflight_state.return_value = True

    coordinator = MissionCoordinator(manager, controller)

    result = coordinator.prepare_mission()

    assert result is MissionState.READY
    assert manager.state is MissionState.READY

    controller.connect.assert_called_once()
    controller.verify_sitl.assert_called_once()
    controller.check_preflight_state.assert_called_once()

@pytest.mark.parametrize(
    ("failed_method", "invalid_result"),
    [
        ("verify_sitl", False),
        ("verify_sitl", None),
        ("check_preflight_state", False),
        ("check_preflight_state", None),
    ],
)
def test_preparation_rejects_unconfirmed_checks(
    failed_method: str,
    invalid_result: object,
) -> None:
    manager = MissionManager()
    controller = MagicMock()

    controller.connect.return_value = None
    controller.verify_sitl.return_value = True
    controller.check_preflight_state.return_value = True

    getattr(controller, failed_method).return_value = invalid_result

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(RuntimeError):
        coordinator.prepare_mission()

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason is not None

def test_mission_cannot_start_when_not_ready() -> None:
    manager = MissionManager()
    controller = MagicMock()
    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(RuntimeError, match="READY"):
        coordinator.start_mission()

    assert manager.state is MissionState.IDLE
    controller.arm.assert_not_called()
    controller.takeoff.assert_not_called()

def test_start_mission_requires_guided_mode_confirmation() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = False

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(RuntimeError, match="GUIDED"):
        coordinator.start_mission(altitude=10.0)

    controller.set_flight_mode.assert_called_once_with("GUIDED")
    controller.arm.assert_not_called()
    controller.takeoff.assert_not_called()

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason == "Mission start failed: GUIDED mode verification failed."

def test_start_mission_reports_unimplemented_execution() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = True
    controller.wait_until_altitude.return_value = True
    controller.get_flight_mode.return_value = "GUIDED"
    controller.recover_landing.return_value = True

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(
        NotImplementedError,
        match="Mission execution is not implemented yet",
    ):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason == (
        "Mission execution is not implemented yet."
    )

    controller.set_flight_mode.assert_called_once_with("GUIDED")
    controller.arm.assert_called_once()
    controller.takeoff.assert_called_once_with(10.0)
    controller.wait_until_altitude.assert_called_once_with(10.0)
    controller.recover_landing.assert_called_once_with()


def test_failed_mission_cannot_be_restarted() -> None:
    manager = MissionManager()
    manager.prepare()
    manager.fail("Simulated mission failure")

    controller = MagicMock()
    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(RuntimeError, match="READY"):
        coordinator.start_mission()

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason == "Simulated mission failure"

    controller.set_flight_mode.assert_not_called()
    controller.arm.assert_not_called()
    controller.takeoff.assert_not_called()


def test_cancelled_mission_cannot_be_restarted() -> None:
    manager = MissionManager()
    manager.prepare()
    manager.cancel()

    controller = MagicMock()
    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(RuntimeError, match="READY"):
        coordinator.start_mission()

    assert manager.state is MissionState.CANCELLED

    controller.set_flight_mode.assert_not_called()
    controller.arm.assert_not_called()
    controller.takeoff.assert_not_called()


@pytest.mark.parametrize(
    "invalid_state",
    [
        MissionState.IDLE,
        MissionState.RUNNING,
        MissionState.COMPLETED,
        MissionState.FAILED,
        MissionState.CANCELLED,
    ],
)
def test_start_mission_rejects_invalid_states(
    invalid_state: MissionState,
) -> None:
    manager = MissionManager()

    if invalid_state is not MissionState.IDLE:
        manager.prepare()

    if invalid_state is MissionState.RUNNING:
        manager.start()
    elif invalid_state is MissionState.COMPLETED:
        manager.start()
        manager.complete()
    elif invalid_state is MissionState.FAILED:
        manager.fail("Simulated failure")
    elif invalid_state is MissionState.CANCELLED:
        manager.cancel()

    controller = MagicMock()
    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(RuntimeError, match="READY"):
        coordinator.start_mission()

    assert manager.state is invalid_state

    controller.set_flight_mode.assert_not_called()
    controller.arm.assert_not_called()
    controller.takeoff.assert_not_called()


def test_invalid_altitude_sends_no_flight_commands() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(
        ValueError,
        match="Takeoff altitude must be a finite positive number",
    ):
        coordinator.start_mission(altitude=0.0)

    assert manager.state is MissionState.READY

    controller.set_flight_mode.assert_not_called()
    controller.arm.assert_not_called()
    controller.takeoff.assert_not_called()
    controller.wait_until_altitude.assert_not_called()
    controller.recover_landing.assert_not_called()

def test_start_mission_succeeds_after_flight_verification() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = True
    controller.wait_until_altitude.return_value = True
    controller.get_flight_mode.return_value = "GUIDED"
    controller.recover_landing.return_value = True

    coordinator = MissionCoordinator(manager, controller)

    result = coordinator.start_mission(altitude=10.0)

    assert result is MissionState.RUNNING
    assert manager.state is MissionState.RUNNING

    controller.set_flight_mode.assert_called_once_with("GUIDED")
    controller.arm.assert_called_once()
    controller.takeoff.assert_called_once_with(10.0)
    controller.wait_until_altitude.assert_called_once_with(10.0)
    controller.recover_landing.assert_not_called()


@pytest.mark.parametrize(
    "invalid_altitude",
    [
        0.0,
        -10.0,
        float("nan"),
        float("inf"),
        float("-inf"),
        True,
        False,
        "10",
        None,
    ],
)
def test_start_mission_rejects_invalid_altitude(
    invalid_altitude: object,
) -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(
        ValueError,
        match="Takeoff altitude must be a finite positive number",
    ):
        coordinator.start_mission(altitude=cast(float | None, invalid_altitude))

    assert manager.state is MissionState.READY

    controller.set_flight_mode.assert_not_called()
    controller.arm.assert_not_called()
    controller.takeoff.assert_not_called()

def test_start_mission_fails_when_guided_mode_is_rejected() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = False

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(RuntimeError):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason is not None

    controller.set_flight_mode.assert_called_once_with("GUIDED")
    controller.arm.assert_not_called()
    controller.takeoff.assert_not_called()
    controller.wait_until_altitude.assert_not_called()
def test_start_mission_fails_when_arming_is_rejected() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = False

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(RuntimeError):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason is not None

    controller.set_flight_mode.assert_called_once_with("GUIDED")
    controller.arm.assert_called_once()
    controller.takeoff.assert_not_called()
    controller.wait_until_altitude.assert_not_called()

def test_start_mission_stops_when_guided_mode_times_out() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.side_effect = TimeoutError(
        "GUIDED mode confirmation timed out."
    )

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(TimeoutError):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason is not None
    assert "GUIDED mode confirmation timed out." in manager.failure_reason

    controller.set_flight_mode.assert_called_once_with("GUIDED")
    controller.arm.assert_not_called()
    controller.takeoff.assert_not_called()
    controller.wait_until_altitude.assert_not_called()

def test_start_mission_stops_when_arming_times_out() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.side_effect = TimeoutError(
        "ARM confirmation timed out."
    )

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(TimeoutError, match="ARM confirmation timed out"):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason is not None
    assert "ARM confirmation timed out." in manager.failure_reason

    controller.set_flight_mode.assert_called_once_with("GUIDED")
    controller.arm.assert_called_once()
    controller.takeoff.assert_not_called()
    controller.wait_until_altitude.assert_not_called()

def test_start_mission_fails_when_takeoff_is_rejected() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = False

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(RuntimeError, match="TAKEOFF verification failed"):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason is not None

    controller.set_flight_mode.assert_called_once_with("GUIDED")
    controller.arm.assert_called_once()
    controller.takeoff.assert_called_once_with(10.0)
    controller.wait_until_altitude.assert_not_called()

def test_start_mission_stops_when_takeoff_times_out() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.side_effect = TimeoutError(
        "TAKEOFF command timed out."
    )

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(TimeoutError, match="TAKEOFF command timed out"):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason is not None
    assert "TAKEOFF command timed out." in manager.failure_reason

    controller.set_flight_mode.assert_called_once_with("GUIDED")
    controller.arm.assert_called_once()
    controller.takeoff.assert_called_once_with(10.0)
    controller.wait_until_altitude.assert_not_called()

def test_start_mission_stops_when_altitude_verification_times_out() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = True
    controller.wait_until_altitude.side_effect = TimeoutError(
        "Target altitude was not reached."
    )
    controller.recover_landing.return_value = True

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(
        TimeoutError,
        match="Target altitude was not reached",
    ):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason is not None
    assert "Target altitude was not reached." in manager.failure_reason

    controller.set_flight_mode.assert_called_once_with("GUIDED")
    controller.arm.assert_called_once()
    controller.takeoff.assert_called_once_with(10.0)
    controller.wait_until_altitude.assert_called_once_with(10.0)
    controller.recover_landing.assert_called_once_with()

def test_start_mission_fails_when_altitude_is_not_confirmed() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = True
    controller.wait_until_altitude.return_value = False
    controller.recover_landing.return_value = True

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(
        RuntimeError,
        match="Altitude verification failed",
    ):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason is not None
    assert "Altitude verification failed" in manager.failure_reason

    controller.set_flight_mode.assert_called_once_with("GUIDED")
    controller.arm.assert_called_once()
    controller.takeoff.assert_called_once_with(10.0)
    controller.wait_until_altitude.assert_called_once_with(10.0)
    controller.recover_landing.assert_called_once_with()

def test_start_mission_requests_recovery_after_altitude_timeout() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = True
    controller.wait_until_altitude.side_effect = TimeoutError(
        "Target altitude was not reached."
    )
    controller.recover_landing.return_value = True

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(TimeoutError, match="Target altitude was not reached"):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason is not None

    controller.set_flight_mode.assert_called_once_with("GUIDED")
    controller.arm.assert_called_once()
    controller.takeoff.assert_called_once_with(10.0)
    controller.wait_until_altitude.assert_called_once_with(10.0)
    controller.recover_landing.assert_called_once_with()

def test_start_mission_reports_recovery_failure() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = True

    controller.wait_until_altitude.side_effect = TimeoutError(
        "Target altitude was not reached."
    )

    controller.recover_landing.side_effect = TimeoutError(
        "Landing could not be confirmed."
    )

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(
        RuntimeError,
        match="Landing recovery failed after altitude timeout",
    ):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason is not None
    assert "Landing recovery failed" in manager.failure_reason

    controller.set_flight_mode.assert_called_once_with("GUIDED")
    controller.arm.assert_called_once()
    controller.takeoff.assert_called_once_with(10.0)
    controller.wait_until_altitude.assert_called_once_with(10.0)
    controller.recover_landing.assert_called_once_with()

def test_start_mission_rejects_unconfirmed_recovery() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = True

    controller.wait_until_altitude.side_effect = TimeoutError(
        "Target altitude was not reached."
    )
    controller.recover_landing.return_value = False

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(
        RuntimeError,
        match="Landing recovery was not confirmed after altitude timeout",
    ):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason is not None
    assert "Landing recovery was not confirmed" in manager.failure_reason

    controller.set_flight_mode.assert_called_once_with("GUIDED")
    controller.arm.assert_called_once()
    controller.takeoff.assert_called_once_with(10.0)
    controller.wait_until_altitude.assert_called_once_with(10.0)
    controller.recover_landing.assert_called_once_with()


def test_start_mission_requests_recovery_after_altitude_connection_error() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = True

    controller.wait_until_altitude.side_effect = ConnectionError(
        "Telemetry connection lost."
    )
    controller.recover_landing.return_value = True

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(ConnectionError, match="Telemetry connection lost"):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason is not None
    assert "Telemetry connection lost" in manager.failure_reason

    controller.set_flight_mode.assert_called_once_with("GUIDED")
    controller.arm.assert_called_once()
    controller.takeoff.assert_called_once_with(10.0)
    controller.wait_until_altitude.assert_called_once_with(10.0)
    controller.recover_landing.assert_called_once_with()

def test_start_mission_reports_recovery_failure_after_connection_loss() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = True

    controller.wait_until_altitude.side_effect = ConnectionError(
        "Telemetry connection lost."
    )
    controller.recover_landing.side_effect = ConnectionError(
        "Recovery connection unavailable."
    )

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(
        RuntimeError,
        match="Landing recovery failed after altitude connection error",
    ):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason is not None
    assert "Landing recovery failed" in manager.failure_reason

    controller.set_flight_mode.assert_called_once_with("GUIDED")
    controller.arm.assert_called_once()
    controller.takeoff.assert_called_once_with(10.0)
    controller.wait_until_altitude.assert_called_once_with(10.0)
    controller.recover_landing.assert_called_once_with()

def test_unimplemented_mission_requests_recovery_after_takeoff() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = True
    controller.wait_until_altitude.return_value = True
    controller.get_flight_mode.return_value = "GUIDED"
    controller.recover_landing.return_value = True

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(NotImplementedError):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED

    controller.set_flight_mode.assert_called_once_with("GUIDED")
    controller.arm.assert_called_once()
    controller.takeoff.assert_called_once_with(10.0)
    controller.wait_until_altitude.assert_called_once_with(10.0)

    controller.recover_landing.assert_called_once_with()

def test_unimplemented_mission_rejects_unconfirmed_recovery() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = True
    controller.wait_until_altitude.return_value = True
    controller.get_flight_mode.return_value = "GUIDED"
    controller.recover_landing.return_value = False

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(
        RuntimeError,
        match="Landing recovery was not confirmed",
    ):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason is not None
    assert "Landing recovery was not confirmed" in manager.failure_reason

    controller.recover_landing.assert_called_once_with()

def test_start_mission_does_not_land_when_takeoff_is_rejected() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = False

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(RuntimeError, match="TAKEOFF verification failed"):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED
    controller.recover_landing.assert_not_called()

def test_start_mission_checks_armed_state_after_takeoff_rejection() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = False
    controller.is_armed.return_value = True

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(
        RuntimeError,
        match="TAKEOFF verification failed",
    ):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED

    controller.is_armed.assert_called_once_with()
    controller.recover_landing.assert_not_called()

def test_start_mission_records_armed_state_after_takeoff_rejection() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = False
    controller.is_armed.return_value = True

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(
        RuntimeError,
        match="TAKEOFF verification failed",
    ):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason is not None
    assert "drone remains ARMED" in manager.failure_reason

    controller.is_armed.assert_called_once_with()
    controller.recover_landing.assert_not_called()

def test_start_mission_rejects_unknown_armed_state_after_takeoff_rejection() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = False
    controller.is_armed.return_value = None

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(
        RuntimeError,
        match="ARM state could not be confirmed",
    ):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason is not None
    assert "ARM state could not be confirmed" in manager.failure_reason

    controller.is_armed.assert_called_once_with()
    controller.recover_landing.assert_not_called()

def test_start_mission_records_disarmed_state_after_takeoff_rejection() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = False
    controller.is_armed.return_value = False

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(
        RuntimeError,
        match="TAKEOFF verification failed",
    ):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason is not None
    assert "drone is DISARMED" in manager.failure_reason

    controller.is_armed.assert_called_once_with()
    controller.recover_landing.assert_not_called()

def test_start_mission_does_not_enter_running_when_takeoff_rejected() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = False
    controller.is_armed.return_value = True

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(
        RuntimeError,
        match="TAKEOFF verification failed",
    ):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED
    assert manager.state is not MissionState.RUNNING

    controller.wait_until_altitude.assert_not_called()
    controller.recover_landing.assert_not_called()

def test_start_mission_does_not_enter_running_when_arming_fails() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = False

    coordinator = MissionCoordinator(manager, controller)

    with patch.object(manager, "start", wraps=manager.start) as start_mock:
        with pytest.raises(RuntimeError, match="ARM verification failed"):
            coordinator.start_mission(altitude=10.0)

        start_mock.assert_not_called()

    assert manager.state is MissionState.FAILED
    controller.takeoff.assert_not_called()
    controller.wait_until_altitude.assert_not_called()

def test_start_mission_does_not_enter_running_when_altitude_unconfirmed() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = True
    controller.wait_until_altitude.return_value = False
    controller.recover_landing.return_value = True

    coordinator = MissionCoordinator(manager, controller)

    with patch.object(manager, "start", wraps=manager.start) as start_mock:
        with pytest.raises(
            RuntimeError,
            match="Altitude verification failed",
        ):
            coordinator.start_mission(altitude=10.0)

        start_mock.assert_not_called()

    assert manager.state is MissionState.FAILED
    controller.recover_landing.assert_called_once_with()

def test_start_mission_does_not_enter_running_after_altitude_timeout() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = True
    controller.wait_until_altitude.side_effect = TimeoutError(
        "Altitude confirmation timed out."
    )
    controller.recover_landing.return_value = True

    coordinator = MissionCoordinator(manager, controller)

    with patch.object(manager, "start", wraps=manager.start) as start_mock:
        with pytest.raises(TimeoutError, match="Altitude confirmation timed out"):
            coordinator.start_mission(altitude=10.0)

        start_mock.assert_not_called()

    assert manager.state is MissionState.FAILED
    controller.recover_landing.assert_called_once_with()

def test_start_mission_does_not_enter_running_after_altitude_connection_loss() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = True
    controller.wait_until_altitude.side_effect = ConnectionError(
        "Telemetry connection lost."
    )
    controller.recover_landing.return_value = True

    coordinator = MissionCoordinator(manager, controller)

    with patch.object(manager, "start", wraps=manager.start) as start_mock:
        with pytest.raises(
            ConnectionError,
            match="Telemetry connection lost",
        ):
            coordinator.start_mission(altitude=10.0)

        start_mock.assert_not_called()

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason is not None
    assert "Telemetry connection lost" in manager.failure_reason

def test_start_mission_keeps_execution_disabled_after_altitude_confirmation() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = True
    controller.wait_until_altitude.return_value = True
    controller.get_flight_mode.return_value = "GUIDED"
    controller.recover_landing.return_value = True

    coordinator = MissionCoordinator(manager, controller)

    with patch.object(manager, "start", wraps=manager.start) as start_mock:
        with pytest.raises(
            NotImplementedError,
            match="Mission execution is not implemented yet",
        ):
            coordinator.start_mission(altitude=10.0)

        start_mock.assert_not_called()

    assert manager.state is MissionState.FAILED
    controller.recover_landing.assert_called_once_with()

def test_start_mission_records_recovery_connection_error() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = True
    controller.wait_until_altitude.return_value = True
    controller.get_flight_mode.return_value = "GUIDED"
    controller.recover_landing.side_effect = ConnectionError(
        "Connection lost during landing recovery."
    )

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(
        RuntimeError,
        match="Landing recovery failed",
    ):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason is not None
    assert "Connection lost during landing recovery" in manager.failure_reason

    controller.recover_landing.assert_called_once_with()

def test_start_mission_rejects_mode_change_after_takeoff() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = True
    controller.wait_until_altitude.return_value = True
    controller.get_flight_mode.return_value = "GUIDED"
    controller.get_flight_mode.return_value = "LAND"
    controller.recover_landing.return_value = True

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(
        RuntimeError,
        match="GUIDED mode lost after takeoff",
    ):
        coordinator.start_mission(altitude=10.0)

    assert manager.state is MissionState.FAILED

    controller.get_flight_mode.assert_called_once_with()
    controller.set_flight_mode.assert_called_once_with("GUIDED")
