"""Deterministic cooperative scheduling; no live transport or flight commands."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, replace
from threading import Event
from typing import cast
from unittest.mock import MagicMock, patch

import pytest

from autonomy.drone_controller import DroneController
from autonomy.flight_supervisor import FlightSupervisor, SafetyEvent, SafetyReport
from autonomy.mission_coordinator import (
    MissionCoordinator,
    MissionPolicyRequired,
    MonitoringConfig,
    MonitoringIssue,
)
from autonomy.mission_manager import MissionManager, MissionState
from telemetry.flight_observation import FlightObservation


class Clock:
    def __init__(self) -> None:
        self.now = 10.0

    def __call__(self) -> float:
        return self.now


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


def config() -> MonitoringConfig:
    return MonitoringConfig(1.0, 0.25, 0.25, 2.0)


Runtime = tuple[MissionManager, MagicMock, FlightSupervisor, MissionCoordinator, Clock]


@pytest.fixture
def runtime() -> Iterator[Runtime]:
    manager = MissionManager()
    manager.prepare()
    source = MagicMock()
    clock = Clock()

    def receive(timeout: float) -> FlightObservation:
        heartbeat = clock.now
        clock.now += 0.1
        return FlightObservation(heartbeat, "GUIDED", True, clock.now, 5.0)

    source.observe_flight.side_effect = receive
    supervisor = FlightSupervisor(source, clock=clock)
    coordinator = MissionCoordinator(manager, source, supervisor)
    with patch("autonomy.mission_coordinator.time.monotonic", side_effect=clock):
        yield manager, source, supervisor, coordinator, clock


def test_start_is_local_and_first_observation_is_immediately_due(
    runtime: Runtime,
) -> None:
    manager, source, _, coordinator, clock = runtime
    status = coordinator.start_monitoring(config())
    assert status.enabled is True
    assert status.next_due_at == clock.now
    assert status.receipt_current is False
    assert status.issue is MonitoringIssue.AWAITING_OBSERVATION
    assert status.operator_intervention_required is False
    assert source.mock_calls == []
    status = coordinator.monitoring_tick()
    assert status.receipt_current is True
    assert status.operator_intervention_required is False
    assert status.next_due_at == 11.0
    assert status.valid_until == pytest.approx(12.1)
    assert manager.state is MissionState.READY
    source.observe_flight.assert_called_once_with(timeout=0.25)


def test_early_ticks_do_not_read_and_schedule_does_not_drift(runtime: Runtime) -> None:
    _, source, _, coordinator, clock = runtime
    coordinator.start_monitoring(config())
    coordinator.monitoring_tick()
    clock.now = 10.9
    assert coordinator.monitoring_tick().receipt_current is True
    assert source.observe_flight.call_count == 1
    clock.now = 11.0
    assert coordinator.monitoring_tick().next_due_at == 12.0
    assert source.observe_flight.call_count == 2


@pytest.mark.parametrize(
    "field",
    [
        "observation_interval",
        "observation_timeout",
        "max_report_age",
        "max_schedule_lateness",
    ],
)
@pytest.mark.parametrize("invalid", [None, True, "1", -1, float("nan"), float("inf")])
def test_config_rejects_invalid_numeric_values(field: str, invalid: object) -> None:
    with pytest.raises(ValueError, match=field):
        replace(config(), **{field: cast(float, invalid)})


@pytest.mark.parametrize(
    "field", ["observation_interval", "observation_timeout", "max_report_age"]
)
def test_positive_limits_reject_zero(field: str) -> None:
    with pytest.raises(ValueError, match=field):
        replace(config(), **{field: 0.0})


def test_zero_lateness_is_valid() -> None:
    assert replace(config(), max_schedule_lateness=0.0).max_schedule_lateness == 0.0


@pytest.mark.parametrize(
    "values", [(1.0, 1.0, 0.0, 3.0), (1.0, 1.5, 0.0, 3.0), (1.0, 0.25, 0.25, 1.0)]
)
def test_incoherent_time_budgets_are_rejected(
    values: tuple[float, float, float, float],
) -> None:
    with pytest.raises(ValueError):
        MonitoringConfig(*values)


def test_start_requires_supervisor_freshness_budget(runtime: Runtime) -> None:
    _, source, _, coordinator, _ = runtime
    with pytest.raises(ValueError, match="Supervisor freshness"):
        coordinator.start_monitoring(MonitoringConfig(3.0, 0.5, 0.25, 4.0))
    assert source.mock_calls == []


def test_duplicate_start_and_config_mutation_are_rejected(runtime: Runtime) -> None:
    _, _, _, coordinator, _ = runtime
    settings = config()
    coordinator.start_monitoring(settings)
    with pytest.raises(RuntimeError, match="already enabled"):
        coordinator.start_monitoring(settings)
    with pytest.raises(FrozenInstanceError):
        settings.__setattr__("observation_interval", 2.0)


def test_monitoring_requires_open_supervisor(runtime: Runtime) -> None:
    manager, source, supervisor, coordinator, _ = runtime
    with pytest.raises(RuntimeError, match="open flight supervisor"):
        MissionCoordinator(manager, source).start_monitoring(config())
    supervisor.close()
    with pytest.raises(RuntimeError, match="open flight supervisor"):
        coordinator.start_monitoring(config())


def test_invalid_config_object_is_rejected_before_io(runtime: Runtime) -> None:
    _, source, _, coordinator, _ = runtime
    with pytest.raises(TypeError, match="MonitoringConfig"):
        coordinator.start_monitoring(cast(MonitoringConfig, {}))
    assert source.mock_calls == []


def test_unrepresentable_interval_is_rejected(runtime: Runtime) -> None:
    _, _, _, coordinator, _ = runtime
    with pytest.raises(ValueError, match="representable"):
        coordinator.start_monitoring(MonitoringConfig(1e-30, 1e-31, 0.0, 1.0))


def test_late_call_never_accepts_healthy_payload_and_skips_backlog(
    runtime: Runtime,
) -> None:
    _, source, _, coordinator, clock = runtime
    coordinator.start_monitoring(config())
    clock.now = 14.0
    status = coordinator.monitoring_tick()
    assert source.observe_flight.call_count == 1
    assert status.issue is MonitoringIssue.OVERDUE
    assert status.receipt_current is False
    assert status.last_report is not None
    assert status.last_report.events == (SafetyEvent.RECEIPT_HEALTHY,)
    assert status.next_due_at == 15.0
    assert coordinator.monitoring_tick().receipt_current is False
    assert source.observe_flight.call_count == 1


def test_missing_ticks_invalidate_previous_good_result_without_io(
    runtime: Runtime,
) -> None:
    _, source, _, coordinator, clock = runtime
    coordinator.start_monitoring(config())
    good = coordinator.monitoring_tick()
    clock.now = 11.2501
    status = coordinator.monitoring_status
    assert status.last_report is good.last_report
    assert status.receipt_current is False
    assert status.issue is MonitoringIssue.OVERDUE
    assert source.observe_flight.call_count == 1


def test_report_expires_at_earliest_payload_freshness_boundary(
    runtime: Runtime,
) -> None:
    _, source, _, coordinator, clock = runtime
    source.observe_flight.side_effect = None
    source.observe_flight.return_value = FlightObservation(
        7.2, "GUIDED", True, 10.0, 5.0
    )
    coordinator.start_monitoring(config())
    status = coordinator.monitoring_tick()
    assert status.valid_until == pytest.approx(10.2)
    clock.now = 10.2
    status = coordinator.monitoring_status
    assert status.issue is MonitoringIssue.EXPIRED
    assert status.receipt_current is False
    assert status.intervention_pending is True


def test_timeout_overrun_does_not_accept_fresh_success(runtime: Runtime) -> None:
    _, source, _, coordinator, clock = runtime

    def overrun(timeout: float) -> FlightObservation:
        clock.now += 0.3
        return FlightObservation(clock.now, "GUIDED", True, clock.now, 5.0)

    source.observe_flight.side_effect = overrun
    coordinator.start_monitoring(config())
    status = coordinator.monitoring_tick()
    assert status.issue is MonitoringIssue.TIMEOUT
    assert status.receipt_current is False
    assert status.operator_intervention_required is True


def test_exact_deadline_limits_are_accepted(runtime: Runtime) -> None:
    _, source, _, coordinator, clock = runtime

    def at_limit(timeout: float) -> FlightObservation:
        clock.now += timeout
        return FlightObservation(clock.now, "GUIDED", True, clock.now, 5.0)

    source.observe_flight.side_effect = at_limit
    coordinator.start_monitoring(config())
    clock.now = 10.25
    assert coordinator.monitoring_tick().receipt_current is True


@pytest.mark.parametrize(
    "failure",
    [
        ConnectionError("Link lost"),
        TimeoutError("Receive timeout"),
        ValueError("Decoder failure"),
    ],
)
def test_failed_observation_is_latched_after_fresh_recovery(
    runtime: Runtime, failure: Exception
) -> None:
    _, source, _, coordinator, clock = runtime
    original = source.observe_flight.side_effect
    source.observe_flight.side_effect = failure
    coordinator.start_monitoring(config())
    failed = coordinator.monitoring_tick()
    assert failed.receipt_current is False
    assert failed.first_incident is not None
    assert failed.first_incident.report is not None
    assert failed.first_incident.report.operator_intervention_required is True
    source.observe_flight.side_effect = original
    clock.now = 11.0
    recovered = coordinator.monitoring_tick()
    assert recovered.receipt_current is True
    assert recovered.operator_intervention_required is True
    assert recovered.intervention_pending is True
    assert recovered.first_incident is failed.first_incident


def test_acknowledgment_is_explicit_auditable_and_does_not_resume_mission(
    runtime: Runtime,
) -> None:
    manager, source, _, coordinator, clock = runtime
    original = source.observe_flight.side_effect
    source.observe_flight.side_effect = ConnectionError("Link lost")
    coordinator.start_monitoring(config())
    failed = coordinator.monitoring_tick()
    assert failed.latest_incident is not None
    source.observe_flight.side_effect = original
    clock.now = 11.0
    coordinator.monitoring_tick()
    status = coordinator.acknowledge_monitoring(
        failed.latest_incident.incident_id,
        "Operator reviewed recovered observation; no flight action authorized.",
    )
    assert status.intervention_pending is False
    assert status.operator_intervention_required is False
    assert status.first_incident is failed.first_incident
    assert status.last_acknowledgment is not None
    assert manager.state is MissionState.READY
    assert [call[0] for call in source.mock_calls] == [
        "observe_flight",
        "observe_flight",
    ]


def test_stale_acknowledgment_id_cannot_clear_new_fault(runtime: Runtime) -> None:
    _, source, _, coordinator, clock = runtime
    original = source.observe_flight.side_effect
    source.observe_flight.side_effect = ConnectionError("First loss")
    coordinator.start_monitoring(config())
    first = coordinator.monitoring_tick()
    assert first.latest_incident is not None
    clock.now = 11.0
    source.observe_flight.side_effect = TimeoutError("Second loss")
    second = coordinator.monitoring_tick()
    assert second.latest_incident is not None
    assert second.latest_incident.incident_id > first.latest_incident.incident_id
    clock.now = 12.0
    source.observe_flight.side_effect = original
    coordinator.monitoring_tick()
    with pytest.raises(RuntimeError, match="latest pending incident"):
        coordinator.acknowledge_monitoring(
            first.latest_incident.incident_id, "Reviewed old issue"
        )
    assert coordinator.monitoring_status.intervention_pending is True
    assert coordinator.monitoring_status.first_incident is first.first_incident


@pytest.mark.parametrize("note", ["", "   ", None])
def test_acknowledgment_requires_note(runtime: Runtime, note: object) -> None:
    _, _, _, coordinator, _ = runtime
    with pytest.raises(ValueError, match="note"):
        coordinator.acknowledge_monitoring(1, cast(str, note))


def test_acknowledgment_cannot_clear_unavailable_observation(runtime: Runtime) -> None:
    _, source, _, coordinator, _ = runtime
    source.observe_flight.side_effect = ConnectionError("Link lost")
    coordinator.start_monitoring(config())
    failed = coordinator.monitoring_tick()
    assert failed.latest_incident is not None
    with pytest.raises(RuntimeError, match="current uncontested"):
        coordinator.acknowledge_monitoring(failed.latest_incident.incident_id, "Seen")


def test_control_window_prevents_poll_without_consuming_messages(
    runtime: Runtime,
) -> None:
    _, source, _, coordinator, _ = runtime
    coordinator.start_monitoring(config())
    assert coordinator._operation_lock.acquire(blocking=False)
    try:
        status = coordinator.monitoring_tick()
    finally:
        coordinator._operation_lock.release()
    assert status.issue is MonitoringIssue.BUSY
    assert status.receipt_current is False
    source.observe_flight.assert_not_called()


def test_nested_poll_is_rejected_and_contested_attempt_remains_invalid(
    runtime: Runtime,
) -> None:
    _, source, _, coordinator, clock = runtime

    def nested(timeout: float) -> FlightObservation:
        assert coordinator.monitoring_tick().issue is MonitoringIssue.BUSY
        return FlightObservation(clock.now, "GUIDED", True, clock.now, 5.0)

    source.observe_flight.side_effect = nested
    coordinator.start_monitoring(config())
    status = coordinator.monitoring_tick()
    assert status.issue is MonitoringIssue.BUSY
    assert status.receipt_current is False
    source.observe_flight.assert_called_once()


def test_one_off_poll_cannot_bypass_runtime_schedule(runtime: Runtime) -> None:
    _, source, _, coordinator, _ = runtime
    coordinator.start_monitoring(config())
    with pytest.raises(RuntimeError, match="monitoring_tick"):
        coordinator.observe_safety()
    source.observe_flight.assert_not_called()


@pytest.mark.parametrize("shutdown", [False, True])
def test_stop_during_observation_discards_late_success(
    runtime: Runtime, shutdown: bool
) -> None:
    manager, source, _, coordinator, clock = runtime

    def close(timeout: float) -> FlightObservation:
        if shutdown:
            coordinator.shutdown()
        else:
            coordinator.stop_monitoring()
        return FlightObservation(clock.now, "GUIDED", True, clock.now, 5.0)

    source.observe_flight.side_effect = close
    coordinator.start_monitoring(config())
    status = coordinator.monitoring_tick()
    assert status.enabled is False
    assert status.in_progress is False
    assert status.receipt_current is False
    assert status.last_report is None
    assert status.issue is (
        MonitoringIssue.SHUTDOWN if shutdown else MonitoringIssue.STOPPED
    )
    assert manager.state is (MissionState.CANCELLED if shutdown else MissionState.READY)
    assert coordinator.last_recovery is None
    coordinator.monitoring_tick()
    source.observe_flight.assert_called_once()
    source.close.assert_not_called()


def test_stop_and_restart_does_not_clear_pending_operator_report(
    runtime: Runtime,
) -> None:
    _, source, _, coordinator, _ = runtime
    coordinator.start_monitoring(config())
    first = coordinator.stop_monitoring()
    assert first.first_incident is not None
    coordinator.stop_monitoring()
    coordinator.start_monitoring(config())
    status = coordinator.monitoring_tick()
    assert status.receipt_current is True
    assert status.intervention_pending is True
    assert status.first_incident is first.first_incident
    source.close.assert_not_called()


@pytest.mark.parametrize("interrupt", [KeyboardInterrupt(), SystemExit(2)])
def test_interruption_invalidates_and_releases_tick(
    runtime: Runtime, interrupt: BaseException
) -> None:
    _, source, _, coordinator, clock = runtime
    original = source.observe_flight.side_effect
    source.observe_flight.side_effect = interrupt
    coordinator.start_monitoring(config())
    with pytest.raises(type(interrupt)):
        coordinator.monitoring_tick()
    status = coordinator.monitoring_status
    assert status.issue is MonitoringIssue.INTERRUPTED
    assert status.receipt_current is False
    assert status.in_progress is False
    assert status.latest_incident is not None
    assert type(interrupt).__name__ in status.latest_incident.detail
    source.observe_flight.side_effect = original
    clock.now = 11.0
    assert coordinator.monitoring_tick().receipt_current is True
    assert coordinator.monitoring_status.intervention_pending is True


def test_unexpected_supervisor_exception_is_reported(runtime: Runtime) -> None:
    _, _, supervisor, coordinator, _ = runtime
    coordinator.start_monitoring(config())
    with patch.object(
        supervisor, "observe", side_effect=RuntimeError("Supervisor failure")
    ):
        status = coordinator.monitoring_tick()
    assert status.issue is MonitoringIssue.OBSERVATION_FAILED
    assert status.latest_incident is not None
    assert "Supervisor failure" in status.latest_incident.detail


@pytest.mark.parametrize(
    "invalid",
    [None, object(), SafetyReport(10.0, None, (SafetyEvent.RECEIPT_HEALTHY,), False)],
)
def test_invalid_supervisor_result_is_not_healthy(
    runtime: Runtime, invalid: object
) -> None:
    _, _, supervisor, coordinator, _ = runtime
    coordinator.start_monitoring(config())
    with patch.object(supervisor, "observe", return_value=invalid):
        status = coordinator.monitoring_tick()
    assert status.issue is MonitoringIssue.INVALID_REPORT
    assert status.receipt_current is False


def test_concurrent_tick_is_nonblocking_and_never_starts_second_read(
    runtime: Runtime,
) -> None:
    _, source, _, coordinator, clock = runtime
    entered, release = Event(), Event()

    def blocked(timeout: float) -> FlightObservation:
        entered.set()
        if not release.wait(timeout=2.0):
            raise RuntimeError("Test observation was not released")
        return FlightObservation(clock.now, "GUIDED", True, clock.now, 5.0)

    source.observe_flight.side_effect = blocked
    coordinator.start_monitoring(config())
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(coordinator.monitoring_tick)
        try:
            assert entered.wait(timeout=2.0)
            assert coordinator.monitoring_tick().issue is MonitoringIssue.BUSY
            assert coordinator.monitoring_status.receipt_current is False
        finally:
            release.set()
        assert future.result(timeout=2.0).receipt_current is False
    source.observe_flight.assert_called_once()


def test_cancellation_preserves_monitoring_and_cannot_be_acknowledged_as_landing(
    runtime: Runtime,
) -> None:
    manager, source, _, coordinator, clock = runtime
    coordinator.start_monitoring(config())
    coordinator.monitoring_tick()
    assert coordinator.cancel_mission() is MissionState.CANCELLED
    clock.now = 11.0
    status = coordinator.monitoring_tick()
    assert status.enabled is True
    assert status.receipt_current is True
    assert status.operator_intervention_required is True
    with pytest.raises(MissionPolicyRequired, match="cancellation"):
        coordinator.acknowledge_monitoring(1, "Cancellation seen")
    assert coordinator.last_recovery is None
    assert manager.state is MissionState.CANCELLED
    assert source.observe_flight.call_count == 2


def test_failed_recovery_remains_visible_after_healthy_observation(
    runtime: Runtime,
) -> None:
    manager, source, _, coordinator, _ = runtime
    source.recover_landing.side_effect = ConnectionError("Recovery failed")
    with pytest.raises(ConnectionError):
        coordinator._run_recovery()
    coordinator.start_monitoring(config())
    status = coordinator.monitoring_tick()
    assert status.receipt_current is True
    assert status.operator_intervention_required is True
    assert coordinator.last_recovery is not None
    assert coordinator.last_recovery.landing_confirmed is False
    assert "Recovery failed" in coordinator.last_recovery.diagnostic
    with pytest.raises(MissionPolicyRequired, match="failed recovery"):
        coordinator.acknowledge_monitoring(1, "Observed new telemetry")
    assert manager.state is MissionState.READY


def test_periodic_observation_never_issues_flight_commands_or_starts_mission(
    runtime: Runtime,
) -> None:
    manager, source, _, coordinator, clock = runtime
    coordinator.start_monitoring(config())
    for tick in (10.0, 11.0, 12.0):
        clock.now = tick
        coordinator.monitoring_tick()
    assert manager.state is MissionState.READY
    assert [call[0] for call in source.mock_calls] == ["observe_flight"] * 3


def test_all_distinct_intervention_conditions_survive_until_acknowledged(
    runtime: Runtime,
) -> None:
    _, source, _, coordinator, clock = runtime
    original = source.observe_flight.side_effect
    coordinator.start_monitoring(config())
    for index, failure in enumerate(
        [
            ConnectionError("Lost link"),
            TimeoutError("Read timeout"),
            ValueError("Decoder fault"),
        ]
    ):
        clock.now = 10.0 + index
        source.observe_flight.side_effect = failure
        coordinator.monitoring_tick()
    clock.now = 13.0
    source.observe_flight.side_effect = original
    status = coordinator.monitoring_tick()
    assert status.receipt_current is True
    assert status.intervention_pending is True
    assert len(status.pending_incidents) == 3
    assert status.pending_safety_events == frozenset(
        {
            SafetyEvent.CONNECTION_LOST,
            SafetyEvent.TELEMETRY_TIMEOUT,
            SafetyEvent.OBSERVER_ERROR,
        }
    )
    assert status.latest_incident is not None
    acknowledged = coordinator.acknowledge_monitoring(
        status.latest_incident.incident_id,
        "Reviewed all listed diagnostics; no flight action authorized.",
    )
    assert acknowledged.pending_incidents == ()
    assert acknowledged.last_acknowledgment is not None
    assert acknowledged.last_acknowledgment.incidents == status.pending_incidents


def test_repeated_same_condition_is_coalesced_without_losing_first_report(
    runtime: Runtime,
) -> None:
    _, source, _, coordinator, clock = runtime
    source.observe_flight.side_effect = ConnectionError("Repeated loss")
    coordinator.start_monitoring(config())
    for index in range(100):
        clock.now = 10.0 + index
        status = coordinator.monitoring_tick()
    assert status.first_incident is not None
    assert status.first_incident.incident_id == 1
    assert status.latest_incident is not None
    assert status.latest_incident.incident_id == 100
    assert status.pending_incidents == (status.first_incident,)


@pytest.mark.parametrize("incident_id", [0, -1, True, "1"])
def test_acknowledgment_rejects_invalid_ids(
    runtime: Runtime, incident_id: object
) -> None:
    _, _, _, coordinator, _ = runtime
    with pytest.raises(ValueError, match="incident ID"):
        coordinator.acknowledge_monitoring(cast(int, incident_id), "Reviewed")


def test_acknowledgment_after_expiry_is_rejected(runtime: Runtime) -> None:
    _, source, _, coordinator, clock = runtime
    original = source.observe_flight.side_effect
    source.observe_flight.side_effect = ConnectionError("Lost link")
    coordinator.start_monitoring(config())
    failed = coordinator.monitoring_tick()
    assert failed.latest_incident is not None
    source.observe_flight.side_effect = original
    clock.now = 11.0
    coordinator.monitoring_tick()
    clock.now = 12.3
    with pytest.raises(RuntimeError, match="current uncontested"):
        coordinator.acknowledge_monitoring(
            failed.latest_incident.incident_id, "Old report reviewed"
        )
    assert coordinator.monitoring_status.intervention_pending is True


def test_already_acknowledged_issue_cannot_be_acknowledged_twice(
    runtime: Runtime,
) -> None:
    _, source, _, coordinator, clock = runtime
    original = source.observe_flight.side_effect
    source.observe_flight.side_effect = ConnectionError("Lost link")
    coordinator.start_monitoring(config())
    failed = coordinator.monitoring_tick()
    assert failed.latest_incident is not None
    source.observe_flight.side_effect = original
    clock.now = 11.0
    coordinator.monitoring_tick()
    coordinator.acknowledge_monitoring(failed.latest_incident.incident_id, "Reviewed")
    with pytest.raises(RuntimeError, match="latest pending incident"):
        coordinator.acknowledge_monitoring(
            failed.latest_incident.incident_id, "Repeated"
        )


def test_restart_is_rejected_until_inflight_observation_finishes(
    runtime: Runtime,
) -> None:
    _, source, _, coordinator, clock = runtime

    def stop_and_restart(timeout: float) -> FlightObservation:
        coordinator.stop_monitoring()
        with pytest.raises(RuntimeError, match="already in progress"):
            coordinator.start_monitoring(config())
        return FlightObservation(clock.now, "GUIDED", True, clock.now, 5.0)

    source.observe_flight.side_effect = stop_and_restart
    coordinator.start_monitoring(config())
    assert coordinator.monitoring_tick().enabled is False
    assert coordinator.start_monitoring(config()).enabled is True


def test_supervisor_closed_between_polls_invalidates_current_report(
    runtime: Runtime,
) -> None:
    _, _, supervisor, coordinator, _ = runtime
    coordinator.start_monitoring(config())
    assert coordinator.monitoring_tick().receipt_current is True
    supervisor.close()
    status = coordinator.monitoring_status
    assert status.receipt_current is False
    assert status.operator_intervention_required is True
    assert status.issue is MonitoringIssue.OBSERVATION_FAILED


@pytest.mark.parametrize("timestamp", [9.0, 11.0, None, True, float("nan")])
def test_invalid_or_foreign_clock_report_cannot_be_used(
    runtime: Runtime, timestamp: object
) -> None:
    _, _, supervisor, coordinator, _ = runtime
    report = SafetyReport(
        cast(float, timestamp),
        FlightObservation(10.0, "GUIDED", True, 10.0, 5.0),
        (SafetyEvent.RECEIPT_HEALTHY,),
        False,
    )
    coordinator.start_monitoring(config())
    with patch.object(supervisor, "observe", return_value=report):
        status = coordinator.monitoring_tick()
    assert status.receipt_current is False
    assert status.issue is MonitoringIssue.INVALID_REPORT


def test_malformed_report_events_fail_closed(runtime: Runtime) -> None:
    _, _, supervisor, coordinator, _ = runtime
    report = SafetyReport(10.0, None, cast(tuple[SafetyEvent, ...], None), False)
    coordinator.start_monitoring(config())
    with patch.object(supervisor, "observe", return_value=report):
        status = coordinator.monitoring_tick()
    assert status.issue is MonitoringIssue.INVALID_REPORT
    assert status.last_report is None


def test_real_ownership_guard_is_preserved_by_scheduled_observation(
    runtime: Runtime,
) -> None:
    manager, _, _, _, clock = runtime
    drone = DroneController()
    connection = MagicMock()
    drone.connection = connection
    coordinator = MissionCoordinator(
        manager, drone, FlightSupervisor(drone, clock=clock)
    )
    coordinator.start_monitoring(config())
    with drone.telemetry_access.claim("controller"):
        status = coordinator.monitoring_tick()
    assert status.receipt_current is False
    assert SafetyEvent.OBSERVATION_BUSY in status.pending_safety_events
    assert connection.mock_calls == []


def test_arm_attempt_cancellation_keeps_monitoring_and_operator_requirement(
    runtime: Runtime,
) -> None:
    manager, source, _, coordinator, _ = runtime
    coordinator.start_monitoring(config())
    coordinator._arm_attempted = True
    with pytest.raises(MissionPolicyRequired):
        coordinator.cancel_mission()
    status = coordinator.monitoring_tick()
    assert status.receipt_current is True
    assert status.operator_intervention_required is True
    assert status.enabled is True
    assert coordinator.last_recovery is None
    assert manager.state is MissionState.READY
    assert [call[0] for call in source.mock_calls] == ["observe_flight"]


def test_shutdown_cannot_be_acknowledged_or_restarted(runtime: Runtime) -> None:
    _, _, _, coordinator, _ = runtime
    coordinator.start_monitoring(config())
    coordinator.shutdown()
    with pytest.raises(MissionPolicyRequired, match="shutdown"):
        coordinator.acknowledge_monitoring(1, "Shutdown reviewed")
    with pytest.raises(RuntimeError, match="closed"):
        coordinator.start_monitoring(config())


def test_unsupported_start_preempts_runtime_supervision_does_not_remove_execution_guard(runtime: Runtime) -> None:
    manager, source, _, coordinator, _ = runtime
    coordinator.start_monitoring(config())
    coordinator.monitoring_tick()
    for method in (
        "set_flight_mode",
        "arm",
        "takeoff",
        "wait_until_altitude",
        "recover_landing",
    ):
        getattr(source, method).return_value = True
    source.get_flight_mode.return_value = "GUIDED"
    _assert_start_rejected(manager, source, coordinator)


def test_successful_recovery_cannot_erase_unacknowledged_failed_recovery(
    runtime: Runtime,
) -> None:
    _, source, _, coordinator, clock = runtime
    coordinator.start_monitoring(config())
    source.recover_landing.side_effect = ConnectionError("First recovery failed")
    with pytest.raises(ConnectionError):
        coordinator._run_recovery()
    status = coordinator.monitoring_tick()
    assert status.receipt_current is True
    assert status.first_incident is not None
    assert status.first_incident.issue is MonitoringIssue.RECOVERY_FAILED
    assert "First recovery failed" in status.first_incident.detail
    first_id = status.first_incident.incident_id
    source.recover_landing.side_effect = None
    source.recover_landing.return_value = True
    assert coordinator._run_recovery() is True
    clock.now = 11.0
    recovered = coordinator.monitoring_tick()
    assert recovered.intervention_pending is True
    assert recovered.operator_intervention_required is True
    assert recovered.first_incident is not None
    assert recovered.first_incident.incident_id == first_id
    assert recovered.latest_incident is not None
    acknowledged = coordinator.acknowledge_monitoring(
        recovered.latest_incident.incident_id,
        "Reviewed failed recovery and subsequent observations; no flight action authorized.",
    )
    assert acknowledged.intervention_pending is False


def test_pending_observation_is_unavailable_without_a_transient_operator_alarm(
    runtime: Runtime,
) -> None:
    _, source, _, coordinator, clock = runtime

    def receive(timeout: float) -> FlightObservation:
        during = coordinator.monitoring_status
        assert during.in_progress is True
        assert during.receipt_current is False
        assert during.operator_intervention_required is False
        return FlightObservation(clock.now, "GUIDED", True, clock.now, 5.0)

    source.observe_flight.side_effect = receive
    coordinator.start_monitoring(config())
    assert coordinator.monitoring_tick().receipt_current is True

def test_omitted_collection_window_preserves_legacy_timeout():
    value = config()

    assert value.collection_window is None
    assert value.collection_timeout == value.observation_timeout


@pytest.mark.parametrize(
    "invalid",
    [
        True,
        False,
        "0.1",
        0,
        -0.1,
        float("nan"),
        float("inf"),
        10**1000,
        0.25,
        0.3,
    ],
)
def test_invalid_collection_window_is_rejected(invalid):
    with pytest.raises(ValueError, match="collection_window"):
        replace(config(), collection_window=invalid)


def test_collection_window_does_not_shorten_freshness_budget():
    original = config()
    value = replace(original, collection_window=0.2)

    assert value.collection_timeout == 0.2
    assert value.observation_timeout == original.observation_timeout
    assert value.required_freshness == original.required_freshness


def test_collection_window_reserves_time_for_evaluation(runtime):
    manager, source, _, coordinator, clock = runtime

    def collect_and_evaluate(timeout):
        assert timeout == 0.2
        clock.now += timeout
        received_at = clock.now

        # Evaluation consumes part of the remaining total call budget.
        clock.now += 0.02
        return FlightObservation(
            received_at,
            "GUIDED",
            True,
            received_at,
            5.0,
        )

    source.observe_flight.side_effect = collect_and_evaluate
    coordinator.start_monitoring(
        replace(config(), collection_window=0.2)
    )

    status = coordinator.monitoring_tick()

    source.observe_flight.assert_called_once_with(timeout=0.2)
    assert status.issue is None
    assert status.receipt_current is True
    assert status.operator_intervention_required is False
    assert manager.state is MissionState.READY


def test_shorter_collection_window_does_not_disable_total_timeout(runtime):
    manager, source, _, coordinator, clock = runtime

    def overrun(timeout):
        assert timeout == 0.2
        clock.now += 0.3
        return FlightObservation(
            clock.now,
            "GUIDED",
            True,
            clock.now,
            5.0,
        )

    source.observe_flight.side_effect = overrun
    coordinator.start_monitoring(
        replace(config(), collection_window=0.2)
    )

    status = coordinator.monitoring_tick()

    source.observe_flight.assert_called_once_with(timeout=0.2)
    assert status.issue is MonitoringIssue.TIMEOUT
    assert status.receipt_current is False
    assert status.operator_intervention_required is True
    assert manager.state is MissionState.READY