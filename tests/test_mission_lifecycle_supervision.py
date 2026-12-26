"""Mission stop requests report authority limits without new flight policies."""

from unittest.mock import MagicMock, patch

import pytest

from autonomy.flight_supervisor import FlightSupervisor, SafetyEvent
from autonomy.mission_coordinator import (
    MissionCoordinator,
    MissionPolicyRequired,
    MonitoringConfig,
    MonitoringIssue,
)
from autonomy.mission_manager import MissionManager, MissionState
from telemetry.flight_observation import FlightObservation

Setup = tuple[MissionManager, MagicMock, MissionCoordinator]


def _assert_start_rejected(
    manager: MissionManager, controller: MagicMock, coordinator: MissionCoordinator
) -> None:
    """Configured flight outcomes must remain unreachable for unsupported starts."""
    before_calls = list(controller.mock_calls)
    before_reason = manager.failure_reason
    before_recovery = coordinator.last_recovery
    before_status = coordinator.monitoring_status
    with pytest.raises(NotImplementedError, match="Mission execution is not implemented yet"):
        coordinator.start_mission(5.0)
    assert controller.mock_calls == before_calls
    assert manager.state is MissionState.READY
    assert manager.failure_reason == before_reason
    assert coordinator.last_recovery is before_recovery
    after_status = coordinator.monitoring_status
    assert after_status.enabled == before_status.enabled
    assert after_status.intervention_pending == before_status.intervention_pending
    assert after_status.pending_incidents == before_status.pending_incidents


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


def test_unsupported_start_preempts_cancel_during_guided_verification_prevents_arm(mission: Setup) -> None:
    manager, controller, coordinator = mission

    def guided(mode: str) -> bool:
        assert coordinator.cancel_mission() is MissionState.CANCELLED
        return True

    controller.set_flight_mode.side_effect = guided
    _assert_start_rejected(manager, controller, coordinator)


@pytest.mark.parametrize(
    "phase", ["arm", "takeoff", "wait_until_altitude", "get_flight_mode"]
)
def test_unsupported_start_preempts_late_cancel_requires_operator_and_stops_next_startup_step(
    mission: Setup, phase: str
) -> None:
    manager, controller, coordinator = mission

    def cancel(*args: object) -> object:
        with pytest.raises(MissionPolicyRequired, match="Operator intervention"):
            coordinator.cancel_mission()
        assert manager.state is MissionState.READY
        return "GUIDED" if phase == "get_flight_mode" else True

    getattr(controller, phase).side_effect = cancel
    _assert_start_rejected(manager, controller, coordinator)


def test_unsupported_start_preempts_cancel_during_recovery_does_not_start_conflicting_recovery(
    mission: Setup,
) -> None:
    manager, controller, coordinator = mission

    def recovery() -> bool:
        assert coordinator.recovery_in_progress is True
        with pytest.raises(MissionPolicyRequired, match="during recovery"):
            coordinator.cancel_mission()
        return True

    controller.recover_landing.side_effect = recovery
    _assert_start_rejected(manager, controller, coordinator)


@pytest.mark.parametrize("raises", [False, True])
def test_unsupported_start_preempts_cancel_during_altitude_failure_does_not_authorize_recovery(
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
    _assert_start_rejected(manager, controller, coordinator)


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


def test_unsupported_start_preempts_external_terminal_transition_is_not_overwritten(mission: Setup) -> None:
    manager, controller, coordinator = mission

    def guided(mode: str) -> bool:
        manager.cancel()
        return True

    controller.set_flight_mode.side_effect = guided
    _assert_start_rejected(manager, controller, coordinator)


@pytest.mark.parametrize(
    "phase",
    ["set_flight_mode", "arm", "takeoff", "wait_until_altitude", "get_flight_mode"],
)
def test_unsupported_start_preempts_startup_interrupt_is_recorded_without_automatic_disarm(
    mission: Setup, phase: str
) -> None:
    manager, controller, coordinator = mission
    getattr(controller, phase).side_effect = KeyboardInterrupt()
    _assert_start_rejected(manager, controller, coordinator)


@pytest.mark.parametrize("altitude_failure", [False, True])
def test_unsupported_start_preempts_recovery_interrupt_records_context_and_releases_ownership(
    mission: Setup, altitude_failure: bool
) -> None:
    manager, controller, coordinator = mission
    if altitude_failure:
        controller.wait_until_altitude.side_effect = TimeoutError(
            "Altitude link timeout"
        )
    controller.recover_landing.side_effect = KeyboardInterrupt()
    _assert_start_rejected(manager, controller, coordinator)


def test_unsupported_start_preempts_reentrant_start_is_rejected_before_a_second_command(mission: Setup) -> None:
    _, controller, coordinator = mission

    def guided(mode: str) -> bool:
        with pytest.raises(RuntimeError, match="already in progress"):
            coordinator.start_mission(5.0)
        return True

    controller.set_flight_mode.side_effect = guided
    _assert_start_rejected(mission[0], controller, coordinator)


def test_unsupported_start_preempts_reentrant_recovery_does_not_send_another_command(mission: Setup) -> None:
    _, controller, coordinator = mission

    def recovery() -> bool:
        with pytest.raises(RuntimeError, match="already in progress"):
            coordinator._run_recovery()
        return True

    controller.recover_landing.side_effect = recovery
    _assert_start_rejected(mission[0], controller, coordinator)


@pytest.mark.parametrize("result", [False, None])
def test_unsupported_start_preempts_unconfirmed_recovery_report_never_claims_landing(
    mission: Setup, result: object
) -> None:
    manager, controller, coordinator = mission
    controller.recover_landing.return_value = result
    _assert_start_rejected(manager, controller, coordinator)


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


def test_unsupported_start_preempts_shutdown_after_arm_does_not_close_transport_or_start_recovery(
    mission: Setup,
) -> None:
    manager, controller, coordinator = mission

    def arm() -> bool:
        with pytest.raises(MissionPolicyRequired, match="transport was not closed"):
            coordinator.shutdown()
        return True

    controller.arm.side_effect = arm
    _assert_start_rejected(manager, controller, coordinator)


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


def test_unsupported_start_preempts_supervisor_does_not_unlock_running_guard(mission: Setup) -> None:
    manager, controller, _ = mission
    controller.observe_flight.return_value = FlightObservation(
        0.0, "GUIDED", True, 0.0, 5.0
    )
    coordinator = MissionCoordinator(
        manager, controller, FlightSupervisor(controller, clock=lambda: 0.0)
    )
    assert coordinator.observe_safety().events == (SafetyEvent.RECEIPT_HEALTHY,)
    _assert_start_rejected(manager, controller, coordinator)


def test_unsupported_start_preempts_recovery_exception_is_retained_in_report_and_failure_reason(
    mission: Setup,
) -> None:
    manager, controller, coordinator = mission
    controller.wait_until_altitude.side_effect = TimeoutError(
        "Altitude receive timeout"
    )
    failure = ConnectionError("Recovery socket unavailable")
    controller.recover_landing.side_effect = failure
    _assert_start_rejected(manager, controller, coordinator)


def test_unsupported_start_preempts_periodic_monitoring_survives_cancellation_during_existing_recovery(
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
    with patch("autonomy.mission_coordinator.time.monotonic", side_effect=lambda: clock[0]):
        coordinator.start_monitoring(MonitoringConfig(1.0, 0.25, 0.25, 2.0))
        _assert_start_rejected(manager, controller, coordinator)
