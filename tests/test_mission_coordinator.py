from unittest.mock import MagicMock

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

@pytest.mark.skip(
    reason="GUIDED mode validation is deferred until mission execution is implemented."
)
@pytest.mark.skip(
    reason="GUIDED mode validation is deferred until mission execution is implemented."
)

def test_start_mission_requires_guided_mode_confirmation() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = False

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(RuntimeError, match="GUIDED"):
        coordinator.start_mission()

    controller.set_flight_mode.assert_called_once_with("GUIDED")
    controller.arm.assert_not_called()
    controller.takeoff.assert_not_called()

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason == "GUIDED flight mode was not confirmed."

@pytest.mark.skip(
    reason="GUIDED mode checks are deferred until mission execution is implemented."
)
def test_start_mission_stops_when_guided_mode_times_out() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.side_effect = TimeoutError(
        "GUIDED mode confirmation timed out."
    )

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(TimeoutError, match="GUIDED"):
        coordinator.start_mission()

    controller.set_flight_mode.assert_called_once_with("GUIDED")
    controller.arm.assert_not_called()
    controller.takeoff.assert_not_called()

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason == "GUIDED mode confirmation timed out."

def test_start_mission_reports_unimplemented_execution() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(
        NotImplementedError,
        match="Mission execution is not implemented yet",
    ):
        coordinator.start_mission()

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason == (
        "Mission execution is not implemented yet."
    )

    controller.set_flight_mode.assert_not_called()
    controller.arm.assert_not_called()
    controller.takeoff.assert_not_called()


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


def test_unimplemented_execution_sends_no_flight_commands() -> None:
    manager = MissionManager()
    manager.prepare()

    controller = MagicMock()
    controller.set_flight_mode.return_value = True

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(
        NotImplementedError,
        match="Mission execution is not implemented yet",
    ):
        coordinator.start_mission()

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason == (
        "Mission execution is not implemented yet."
    )

    controller.set_flight_mode.assert_not_called()
    controller.arm.assert_not_called()
    controller.takeoff.assert_not_called()