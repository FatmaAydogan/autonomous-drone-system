"""Mission stop requests report authority limits without new flight policies."""

from unittest.mock import MagicMock, patch

import pytest

from autonomy.flight_supervisor import FlightSupervisor, SafetyEvent
from autonomy.mission_coordinator import (
    MissionCancellationRequested,
    MissionCoordinator,
    MissionPolicyRequired,
    MonitoringConfig,
    MonitoringIssue,
)
from autonomy.mission_manager import MissionManager, MissionState
from telemetry.flight_observation import FlightObservation

Setup = tuple[MissionManager, MagicMock, MissionCoordinator]


@pytest.fixture
def mission() -> Setup:
    manager = MissionManager()
    manager.prepare()
    controller = MagicMock()
    for method in (
        "set_flight_mode",
        "arm",
        "takeoff",
        "wait_until_altitude",
        "recover_landing",
    ):
        getattr(controller, method).return_value = True
    controller.get_flight_mode.return_value = "GUIDED"
    return manager, controller, MissionCoordinator(manager, controller)


def test_pre_arm_cancel_is_logical_and_sends_no_flight_commands(mission: Setup) -> None:
    manager, controller, coordinator = mission
    assert coordinator.cancel_mission() is MissionState.CANCELLED
    with pytest.raises(RuntimeError, match="READY"):
        coordinator.start_mission(5.0)
    assert manager.state is MissionState.CANCELLED
    assert controller.mock_calls == []


def test_cancel_during_guided_verification_prevents_arm(mission: Setup) -> None:
    manager, controller, coordinator = mission

    def guided(mode: str) -> bool:
        assert coordinator.cancel_mission() is MissionState.CANCELLED
        return True

    controller.set_flight_mode.side_effect = guided
    with pytest.raises(MissionCancellationRequested, match="before ARM"):
        coordinator.start_mission(5.0)
    assert manager.state is MissionState.CANCELLED
    controller.arm.assert_not_called()
    controller.takeoff.assert_not_called()
    controller.recover_landing.assert_not_called()


@pytest.mark.parametrize(
    "phase", ["arm", "takeoff", "wait_until_altitude", "get_flight_mode"]
)
def test_late_cancel_requires_operator_and_stops_next_startup_step(
    mission: Setup, phase: str
) -> None:
    manager, controller, coordinator = mission

    def cancel(*args: object) -> object:
        with pytest.raises(MissionPolicyRequired, match="Operator intervention"):
            coordinator.cancel_mission()
        assert manager.state is MissionState.READY
        return "GUIDED" if phase == "get_flight_mode" else True

    getattr(controller, phase).side_effect = cancel
    with pytest.raises(MissionPolicyRequired, match="operator intervention"):
        coordinator.start_mission(5.0)
    assert manager.state is MissionState.FAILED
    assert coordinator.cancellation_requested is True
    controller.recover_landing.assert_not_called()
    controller.disarm.assert_not_called()
    if phase == "arm":
        controller.takeoff.assert_not_called()
    elif phase == "takeoff":
        controller.wait_until_altitude.assert_not_called()


def test_cancel_during_recovery_does_not_start_conflicting_recovery(
    mission: Setup,
) -> None:
    manager, controller, coordinator = mission

    def recovery() -> bool:
        assert coordinator.recovery_in_progress is True
        with pytest.raises(MissionPolicyRequired, match="during recovery"):
            coordinator.cancel_mission()
        return True

    controller.recover_landing.side_effect = recovery
    with pytest.raises(MissionPolicyRequired, match="requested during recovery"):
        coordinator.start_mission(5.0)
    assert manager.state is MissionState.FAILED
    assert coordinator.last_recovery is not None
    assert coordinator.last_recovery.landing_confirmed is True
    assert coordinator.recovery_in_progress is False
    controller.recover_landing.assert_called_once_with()
    controller.disarm.assert_not_called()


@pytest.mark.parametrize("raises", [False, True])
def test_cancel_during_altitude_failure_does_not_authorize_recovery(
    mission: Setup, raises: bool
) -> None:
    manager, controller, coordinator = mission

    def altitude(target: float) -> bool:
        with pytest.raises(MissionPolicyRequired):
            coordinator.cancel_mission()
        if raises:
            raise TimeoutError("Altitude failure during cancellation")
        return False

    controller.wait_until_altitude.side_effect = altitude
    with pytest.raises(MissionPolicyRequired):
        coordinator.start_mission(5.0)
    assert manager.state is MissionState.FAILED
    controller.recover_landing.assert_not_called()
    if raises:
        assert manager.failure_reason is not None
        assert "Altitude failure during cancellation" in manager.failure_reason


def test_running_state_without_local_arm_history_requires_operator() -> None:
    manager = MissionManager()
    manager.prepare()
    manager.start()
    controller = MagicMock()
    coordinator = MissionCoordinator(manager, controller)
    with pytest.raises(MissionPolicyRequired):
        coordinator.cancel_mission()
    assert manager.state is MissionState.RUNNING
    assert coordinator.cancellation_requested is True
    assert controller.mock_calls == []


def test_external_terminal_transition_is_not_overwritten(mission: Setup) -> None:
    manager, controller, coordinator = mission

    def guided(mode: str) -> bool:
        manager.cancel()
        return True

    controller.set_flight_mode.side_effect = guided
    with pytest.raises(RuntimeError, match="state changed during startup"):
        coordinator.start_mission(5.0)
    assert manager.state is MissionState.CANCELLED
    controller.arm.assert_not_called()


@pytest.mark.parametrize(
    "phase",
    ["set_flight_mode", "arm", "takeoff", "wait_until_altitude", "get_flight_mode"],
)
def test_startup_interrupt_is_recorded_without_automatic_disarm(
    mission: Setup, phase: str
) -> None:
    manager, controller, coordinator = mission
    getattr(controller, phase).side_effect = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        coordinator.start_mission(5.0)
    assert manager.state is MissionState.FAILED
    assert manager.failure_reason is not None
    assert "KeyboardInterrupt" in manager.failure_reason
    assert "unsafe or unknown" in manager.failure_reason
    controller.recover_landing.assert_not_called()
    controller.disarm.assert_not_called()


@pytest.mark.parametrize("altitude_failure", [False, True])
def test_recovery_interrupt_records_context_and_releases_ownership(
    mission: Setup, altitude_failure: bool
) -> None:
    manager, controller, coordinator = mission
    if altitude_failure:
        controller.wait_until_altitude.side_effect = TimeoutError(
            "Altitude link timeout"
        )
    controller.recover_landing.side_effect = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        coordinator.start_mission(5.0)
    assert manager.state is MissionState.FAILED
    assert coordinator.recovery_in_progress is False
    assert coordinator.last_recovery is not None
    assert coordinator.last_recovery.interrupted is True
    assert coordinator.last_recovery.landing_confirmed is False
    assert manager.failure_reason is not None
    assert "KeyboardInterrupt" in manager.failure_reason
    if altitude_failure:
        assert "Altitude link timeout" in manager.failure_reason
    controller.disarm.assert_not_called()


def test_reentrant_start_is_rejected_before_a_second_command(mission: Setup) -> None:
    _, controller, coordinator = mission

    def guided(mode: str) -> bool:
        with pytest.raises(RuntimeError, match="already in progress"):
            coordinator.start_mission(5.0)
        return True

    controller.set_flight_mode.side_effect = guided
    with pytest.raises(NotImplementedError):
        coordinator.start_mission(5.0)
    controller.set_flight_mode.assert_called_once_with("GUIDED")
    controller.arm.assert_called_once()


def test_reentrant_recovery_does_not_send_another_command(mission: Setup) -> None:
    _, controller, coordinator = mission

    def recovery() -> bool:
        with pytest.raises(RuntimeError, match="already in progress"):
            coordinator._run_recovery()
        return True

    controller.recover_landing.side_effect = recovery
    with pytest.raises(NotImplementedError):
        coordinator.start_mission(5.0)
    controller.recover_landing.assert_called_once_with()
    assert coordinator.last_recovery is not None
    assert coordinator.last_recovery.attempt == 1


@pytest.mark.parametrize("result", [False, None])
def test_unconfirmed_recovery_report_never_claims_landing(
    mission: Setup, result: object
) -> None:
    manager, controller, coordinator = mission
    controller.recover_landing.return_value = result
    with pytest.raises(RuntimeError, match="not confirmed"):
        coordinator.start_mission(5.0)
    assert manager.state is MissionState.FAILED
    assert coordinator.last_recovery is not None
    assert coordinator.last_recovery.landing_confirmed is False


def test_shutdown_stops_observer_and_blocks_future_startup() -> None:
    manager = MissionManager()
    manager.prepare()
    controller = MagicMock()
    supervisor = FlightSupervisor(controller, clock=lambda: 0.0)
    coordinator = MissionCoordinator(manager, controller, supervisor)
    coordinator.shutdown()
    coordinator.shutdown()
    assert manager.state is MissionState.CANCELLED
    assert coordinator.observe_safety().events == (SafetyEvent.OBSERVATION_STOPPED,)
    with pytest.raises(RuntimeError, match="closed"):
        coordinator.start_mission(5.0)
    with pytest.raises(RuntimeError, match="closed"):
        coordinator.prepare_mission()
    assert controller.mock_calls == []


def test_shutdown_after_arm_does_not_close_transport_or_start_recovery(
    mission: Setup,
) -> None:
    manager, controller, coordinator = mission

    def arm() -> bool:
        with pytest.raises(MissionPolicyRequired, match="transport was not closed"):
            coordinator.shutdown()
        return True

    controller.arm.side_effect = arm
    with pytest.raises(MissionPolicyRequired):
        coordinator.start_mission(5.0)
    assert manager.state is MissionState.FAILED
    controller.takeoff.assert_not_called()
    controller.recover_landing.assert_not_called()
    controller.close.assert_not_called()
    controller.disarm.assert_not_called()


def test_observation_is_optional_and_does_not_mutate_mission_state() -> None:
    manager = MissionManager()
    manager.prepare()
    controller = MagicMock()
    controller.observe_flight.return_value = FlightObservation()
    coordinator = MissionCoordinator(manager, controller, FlightSupervisor(controller))
    assert coordinator.observe_safety().operator_intervention_required is True
    assert manager.state is MissionState.READY
    controller.arm.assert_not_called()
    controller.recover_landing.assert_not_called()


def test_supervisor_does_not_unlock_running_guard(mission: Setup) -> None:
    manager, controller, _ = mission
    controller.observe_flight.return_value = FlightObservation(
        0.0, "GUIDED", True, 0.0, 5.0
    )
    coordinator = MissionCoordinator(
        manager, controller, FlightSupervisor(controller, clock=lambda: 0.0)
    )
    assert coordinator.observe_safety().events == (SafetyEvent.RECEIPT_HEALTHY,)
    with (
        patch.object(manager, "start", wraps=manager.start) as start,
        pytest.raises(NotImplementedError),
    ):
        coordinator.start_mission(5.0)
    start.assert_not_called()
    assert manager.state is MissionState.FAILED


def test_recovery_exception_is_retained_in_report_and_failure_reason(
    mission: Setup,
) -> None:
    manager, controller, coordinator = mission
    controller.wait_until_altitude.side_effect = TimeoutError(
        "Altitude receive timeout"
    )
    failure = ConnectionError("Recovery socket unavailable")
    controller.recover_landing.side_effect = failure
    with pytest.raises(RuntimeError) as raised:
        coordinator.start_mission(5.0)
    assert raised.value.__cause__ is failure
    assert coordinator.last_recovery is not None
    assert coordinator.last_recovery.landing_confirmed is False
    assert "Recovery socket unavailable" in coordinator.last_recovery.diagnostic
    assert manager.failure_reason is not None
    assert "Altitude receive timeout" in manager.failure_reason
    assert "Recovery socket unavailable" in manager.failure_reason


def test_periodic_monitoring_survives_cancellation_during_existing_recovery(
    mission: Setup,
) -> None:
    manager, controller, _ = mission
    clock = [10.0]
    supervisor = FlightSupervisor(controller, clock=lambda: clock[0])
    coordinator = MissionCoordinator(manager, controller, supervisor)

    def recovery() -> bool:
        with pytest.raises(MissionPolicyRequired, match="during recovery"):
            coordinator.cancel_mission()
        assert coordinator.monitoring_tick().issue is MonitoringIssue.BUSY
        return True

    controller.recover_landing.side_effect = recovery
    with patch(
        "autonomy.mission_coordinator.time.monotonic", side_effect=lambda: clock[0]
    ):
        coordinator.start_monitoring(MonitoringConfig(1.0, 0.25, 0.25, 2.0))
        with pytest.raises(MissionPolicyRequired, match="requested during recovery"):
            coordinator.start_mission(5.0)
        clock[0] = 11.0
        controller.observe_flight.return_value = FlightObservation(
            11.0, "GUIDED", True, 11.0, 5.0
        )
        status = coordinator.monitoring_tick()
    assert status.enabled is True
    assert status.receipt_current is True
    assert status.operator_intervention_required is True
    assert status.first_incident is not None
    assert status.first_incident.issue is MonitoringIssue.BUSY
    assert coordinator.last_recovery is not None
    assert coordinator.last_recovery.landing_confirmed is True
    assert manager.state is MissionState.FAILED
    assert manager.failure_reason is not None
    assert "Cancellation" in manager.failure_reason
    controller.recover_landing.assert_called_once_with()
    controller.disarm.assert_not_called()
