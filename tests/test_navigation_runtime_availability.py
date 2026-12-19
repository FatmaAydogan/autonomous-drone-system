"""Live runtime availability is derived, never scheduled or latched here."""

from collections.abc import Iterator
from dataclasses import FrozenInstanceError, replace
from typing import Any, cast
from unittest.mock import MagicMock, patch

import pytest

from autonomy.flight_supervisor import FlightSupervisor, SafetyEvent
from autonomy.mission_coordinator import (
    MissionCoordinator,
    MonitoringConfig,
    MonitoringIssue,
)
from autonomy.mission_manager import MissionManager, MissionState
from navigation.observation_adapter import position_from_report
from navigation.runtime_availability import (
    NavigationAvailability,
    navigation_availability,
)
from telemetry.flight_observation import FlightObservation, PositionSnapshot
from telemetry.ownership import TelemetryOwnership


class Clock:
    now = 10.0

    def __call__(self) -> float:
        return self.now


Runtime = tuple[
    MissionManager,
    MagicMock,
    FlightSupervisor,
    MissionCoordinator,
    Clock,
    TelemetryOwnership,
]


def config() -> MonitoringConfig:
    return MonitoringConfig(1.0, 0.25, 0.25, 2.0)


def fresh(clock: Clock) -> FlightObservation:
    heartbeat = clock.now
    clock.now += 0.1
    snapshot = PositionSnapshot(38, 29, 10, 1, 1, clock.now)
    return FlightObservation(
        heartbeat,
        "GUIDED",
        True,
        clock.now,
        10,
        position=snapshot,
    )


@pytest.fixture
def runtime() -> Iterator[Runtime]:
    manager = MissionManager()
    manager.prepare()
    source = MagicMock()
    clock = Clock()
    ownership = TelemetryOwnership()

    def observe(timeout: float) -> FlightObservation:
        with ownership.claim("observer"):
            return fresh(clock)

    source.observe_flight.side_effect = observe
    supervisor = FlightSupervisor(source, clock=clock)
    coordinator = MissionCoordinator(manager, source, supervisor)
    with patch("autonomy.mission_coordinator.time.monotonic", side_effect=clock):
        yield manager, source, supervisor, coordinator, clock, ownership


def available(
    coordinator: MissionCoordinator, age: float = 2.0
) -> NavigationAvailability:
    return navigation_availability(
        coordinator,
        age,
        expected_system=1,
        expected_component=1,
    )


def start(runtime: Runtime) -> None:
    runtime[3].start_monitoring(config())
    runtime[3].monitoring_tick()


def test_healthy_runtime_yields_original_immutable_snapshot_without_io(
    runtime: Runtime,
) -> None:
    manager, source, _, coordinator, clock, _ = runtime
    start(runtime)
    calls = list(source.mock_calls)
    result = available(coordinator)
    assert result.available and result.reason is None
    assert result.position is not None
    assert result.monitoring.last_report is not None
    assert result.monitoring.last_report.observation is not None
    assert result.position is result.monitoring.last_report.observation.position
    assert result.checked_at == clock.now
    assert result.valid_until == 12.0
    assert result.source_age_verified is False
    assert source.mock_calls == calls
    assert manager.state is MissionState.READY
    with pytest.raises(FrozenInstanceError):
        cast(Any, result).reason = "bypass"
    with pytest.raises(FrozenInstanceError):
        cast(Any, result.position).latitude = 0


def test_not_started_query_never_starts_monitoring(runtime: Runtime) -> None:
    manager, source, _, coordinator, _, _ = runtime
    result = available(coordinator)
    assert not result.available and result.position is None
    assert result.reason == "NOT_STARTED"
    source.observe_flight.assert_not_called()
    assert manager.state is MissionState.READY


def test_awaiting_first_observation_is_unavailable(runtime: Runtime) -> None:
    coordinator = runtime[3]
    coordinator.start_monitoring(config())
    result = available(coordinator)
    assert not result.available and result.reason == "AWAITING_OBSERVATION"
    runtime[1].observe_flight.assert_not_called()


def test_navigation_age_can_expire_before_runtime_report(runtime: Runtime) -> None:
    start(runtime)
    coordinator = runtime[3]
    assert coordinator.monitoring_status.receipt_current
    result = available(coordinator, 0.05)
    assert not result.available and result.position is None
    assert result.reason == "EXPIRED"
    assert coordinator.monitoring_status.receipt_current
    assert not coordinator.monitoring_status.intervention_pending


def test_missed_monitoring_tick_invalidates_previously_good_navigation(
    runtime: Runtime,
) -> None:
    start(runtime)
    assert available(runtime[3]).available
    runtime[4].now = 11.26
    result = available(runtime[3])
    assert not result.available and result.position is None
    assert result.reason == "OVERDUE"
    assert result.monitoring.intervention_pending


@pytest.mark.parametrize("missing", ["position", "heartbeat"])
def test_missing_navigation_fields_never_become_available(
    runtime: Runtime, missing: str
) -> None:
    _, source, _, coordinator, clock, _ = runtime

    def observe(timeout: float) -> FlightObservation:
        value = fresh(clock)
        return (
            replace(value, position=None)
            if missing == "position"
            else replace(
                value,
                heartbeat_received_at=None,
            )
        )

    source.observe_flight.side_effect = observe
    start(runtime)
    result = available(coordinator)
    assert not result.available and result.position is None
    assert result.reason == (
        "INVALID" if missing == "position" else "OBSERVATION_FAILED"
    )


@pytest.mark.parametrize(
    "error", [ConnectionError("lost"), OSError("closed"), RuntimeError("bad")]
)
def test_connection_or_observer_failure_cannot_supply_navigation(
    runtime: Runtime, error: Exception
) -> None:
    runtime[1].observe_flight.side_effect = error
    start(runtime)
    result = available(runtime[3])
    assert not result.available and result.position is None
    assert result.reason == "OBSERVATION_FAILED"
    assert result.monitoring.operator_intervention_required


def test_stopped_monitoring_rejects_still_fresh_cached_report(runtime: Runtime) -> None:
    start(runtime)
    before = available(runtime[3])
    assert before.available
    runtime[3].stop_monitoring()
    after = available(runtime[3])
    assert not after.available and after.reason == "STOPPED"
    assert after.position is None
    assert before.available  # Immutable history is not a reusable authorization.


@pytest.mark.parametrize("started", [False, True])
def test_shutdown_is_explicit_and_unavailable(runtime: Runtime, started: bool) -> None:
    if started:
        start(runtime)
    runtime[3].shutdown()
    result = available(runtime[3])
    assert not result.available and result.reason == "SHUTDOWN"
    assert result.monitoring.shutdown_requested
    assert runtime[0].state is MissionState.CANCELLED


@pytest.mark.parametrize("direct_manager_cancel", [False, True])
def test_cancellation_invalidates_even_fresh_navigation(
    runtime: Runtime, direct_manager_cancel: bool
) -> None:
    start(runtime)
    if direct_manager_cancel:
        runtime[0].cancel()
    else:
        runtime[3].cancel_mission()
    result = available(runtime[3])
    assert not result.available and result.reason == "CANCELLED"
    assert result.monitoring.cancellation_requested
    assert result.position is None
    assert runtime[0].state is MissionState.CANCELLED


def test_pending_intervention_survives_healthy_recovery_until_explicit_ack(
    runtime: Runtime,
) -> None:
    manager, source, _, coordinator, clock, _ = runtime
    original = source.observe_flight.side_effect
    source.observe_flight.side_effect = ConnectionError("lost")
    start(runtime)
    clock.now = 11.0
    source.observe_flight.side_effect = original
    coordinator.monitoring_tick()
    status = coordinator.monitoring_status
    assert status.receipt_current and status.intervention_pending
    result = available(coordinator)
    assert not result.available and result.reason == "OPERATOR_INTERVENTION"
    assert result.position is None
    assert coordinator.monitoring_status.intervention_pending
    assert status.latest_incident is not None
    coordinator.acknowledge_monitoring(
        status.latest_incident.incident_id, "Reviewed diagnostics"
    )
    assert available(coordinator).available
    assert manager.state is MissionState.READY
    assert all(c[0] == "observe_flight" for c in source.mock_calls)


def test_real_ownership_contention_blocks_observation_and_navigation(
    runtime: Runtime,
) -> None:
    coordinator, ownership = runtime[3], runtime[5]
    coordinator.start_monitoring(config())
    with ownership.claim("controller"):
        coordinator.monitoring_tick()
        result = available(coordinator)
    assert not result.available and result.position is None
    assert SafetyEvent.OBSERVATION_BUSY in result.monitoring.pending_safety_events
    assert runtime[0].state is MissionState.READY


def test_observation_in_progress_is_unavailable_without_recursive_poll(
    runtime: Runtime,
) -> None:
    _, source, _, coordinator, clock, _ = runtime
    inside: list[NavigationAvailability] = []

    def observe(timeout: float) -> FlightObservation:
        inside.append(available(coordinator))
        return fresh(clock)

    source.observe_flight.side_effect = observe
    start(runtime)
    assert len(inside) == 1
    assert not inside[0].available and inside[0].reason == "OBSERVATION_IN_PROGRESS"
    assert not inside[0].monitoring.intervention_pending
    assert available(coordinator).available
    source.observe_flight.assert_called_once()


def test_late_observation_never_produces_available_navigation(runtime: Runtime) -> None:
    coordinator = runtime[3]
    coordinator.start_monitoring(config())
    runtime[4].now = 10.26
    coordinator.monitoring_tick()
    result = available(coordinator)
    assert not result.available and result.reason == "OVERDUE"


def test_timeout_overrun_rejects_healthy_payload(runtime: Runtime) -> None:
    _, source, _, coordinator, clock, _ = runtime

    def slow(timeout: float) -> FlightObservation:
        clock.now += 0.3
        return fresh(clock)

    source.observe_flight.side_effect = slow
    start(runtime)
    result = available(coordinator)
    assert not result.available and result.reason == "TIMEOUT"


@pytest.mark.parametrize(
    "action,reason",
    [
        ("cancel_mission", "CANCELLED"),
        ("shutdown", "SHUTDOWN"),
        ("stop_monitoring", "STOPPED"),
    ],
)
def test_lifecycle_change_during_conversion_rejects_candidate(
    runtime: Runtime, action: str, reason: str
) -> None:
    coordinator = runtime[3]
    start(runtime)

    def convert(*args: Any, **kwargs: Any):
        value = position_from_report(*args, **kwargs)
        getattr(coordinator, action)()
        return value

    with patch(
        "navigation.runtime_availability.position_from_report", side_effect=convert
    ):
        result = available(coordinator)
    assert not result.available and result.position is None
    assert result.reason == reason


def test_navigation_snapshot_expiring_during_conversion_is_rejected(
    runtime: Runtime,
) -> None:
    coordinator, clock = runtime[3], runtime[4]
    start(runtime)
    count = 0

    def convert(*args: Any, **kwargs: Any):
        nonlocal count
        count += 1
        value = position_from_report(*args, **kwargs)
        if count == 1:
            clock.now = 10.21
        return value

    with patch(
        "navigation.runtime_availability.position_from_report", side_effect=convert
    ):
        result = available(coordinator, 0.2)
    assert not result.available and result.reason == "EXPIRED"


def test_safety_mode_event_blocks_without_changing_mode(runtime: Runtime) -> None:
    _, source, _, coordinator, clock, _ = runtime

    def observe(timeout: float) -> FlightObservation:
        return replace(fresh(clock), flight_mode="RTL")

    source.observe_flight.side_effect = observe
    start(runtime)
    result = available(coordinator)
    assert not result.available
    assert SafetyEvent.UNEXPECTED_MODE in result.monitoring.pending_safety_events
    assert all(c[0] == "observe_flight" for c in source.mock_calls)


def test_repeated_passive_queries_never_clear_or_acknowledge_fault(
    runtime: Runtime,
) -> None:
    runtime[1].observe_flight.side_effect = ConnectionError("lost")
    start(runtime)
    before = runtime[3].monitoring_status
    for _ in range(5):
        assert not available(runtime[3]).available
    after = runtime[3].monitoring_status
    assert before.pending_incidents == after.pending_incidents
    assert after.intervention_pending and after.last_acknowledgment is None
    assert runtime[0].state is MissionState.READY


def test_restart_does_not_clear_prior_stop_incident(runtime: Runtime) -> None:
    start(runtime)
    runtime[3].stop_monitoring()
    runtime[3].start_monitoring(config())
    runtime[3].monitoring_tick()
    result = available(runtime[3])
    assert not result.available and result.reason == "OPERATOR_INTERVENTION"
    assert result.monitoring.receipt_current


@pytest.mark.parametrize("age", [True, 0, -1, float("nan"), float("inf")])
def test_invalid_navigation_configuration_is_not_available(
    runtime: Runtime, age: float
) -> None:
    start(runtime)
    result = available(runtime[3], age)
    assert not result.available and result.reason == "INVALID"


def test_runtime_report_expiry_is_detected_before_schedule_lateness(
    runtime: Runtime,
) -> None:
    _, source, _, coordinator, clock, _ = runtime

    def observe(timeout: float) -> FlightObservation:
        return replace(fresh(clock), heartbeat_received_at=7.3)

    source.observe_flight.side_effect = observe
    start(runtime)
    assert available(coordinator, 3).available
    clock.now = 10.3
    result = available(coordinator, 3)
    assert not result.available and result.reason == "EXPIRED"
    assert result.monitoring.issue is MonitoringIssue.EXPIRED


def test_supervisor_closed_invalidates_existing_runtime_report(
    runtime: Runtime,
) -> None:
    start(runtime)
    runtime[2].close()
    result = available(runtime[3])
    assert not result.available and result.position is None
    assert result.reason == "OBSERVATION_FAILED"


def test_healthy_geometry_cannot_bypass_pending_runtime_intervention(
    runtime: Runtime,
) -> None:
    _, source, _, coordinator, clock, _ = runtime
    original = source.observe_flight.side_effect
    source.observe_flight.side_effect = ConnectionError("lost")
    start(runtime)
    source.observe_flight.side_effect = original
    clock.now = 11.0
    coordinator.monitoring_tick()
    report = coordinator.monitoring_status.last_report
    assert report is not None
    assert (
        position_from_report(
            report, 2, expected_system=1, expected_component=1, now=clock.now
        ).latitude
        == 38
    )
    result = available(coordinator)
    assert not result.available and result.reason == "OPERATOR_INTERVENTION"
    assert result.position is None


def test_lifecycle_flags_are_immutable_and_do_not_mutate_cached_status(
    runtime: Runtime,
) -> None:
    start(runtime)
    old = runtime[3].monitoring_status
    assert not old.cancellation_requested and not old.shutdown_requested
    runtime[3].cancel_mission()
    current = runtime[3].monitoring_status
    assert current.cancellation_requested
    assert not old.cancellation_requested
    with pytest.raises(FrozenInstanceError):
        cast(Any, current).cancellation_requested = False


def test_other_thread_ownership_contention_cannot_become_navigation(
    runtime: Runtime,
) -> None:
    from concurrent.futures import ThreadPoolExecutor

    coordinator, ownership = runtime[3], runtime[5]
    coordinator.start_monitoring(config())
    with ThreadPoolExecutor(max_workers=1) as executor, ownership.claim("controller"):
        status = executor.submit(coordinator.monitoring_tick).result(timeout=2)
    assert not status.receipt_current
    result = available(coordinator)
    assert not result.available and result.position is None
    assert SafetyEvent.OBSERVATION_BUSY in result.monitoring.pending_safety_events
    assert all(c[0] == "observe_flight" for c in runtime[1].mock_calls)


def test_new_healthy_report_during_conversion_requires_fresh_evaluation(
    runtime: Runtime,
) -> None:
    coordinator, clock = runtime[3], runtime[4]
    start(runtime)

    def convert(*args: Any, **kwargs: Any):
        value = position_from_report(*args, **kwargs)
        clock.now = 11.0
        coordinator.monitoring_tick()
        return value

    with patch(
        "navigation.runtime_availability.position_from_report", side_effect=convert
    ):
        result = available(coordinator)
    assert not result.available and result.reason == "MONITORING_CHANGED"
    assert result.position is None
    assert available(coordinator).available


@pytest.mark.parametrize(
    "invalid_clock,reason",
    [
        (float("nan"), "INVALID_CLOCK"),
        (float("inf"), "OVERDUE"),
        (10.05, "INVALID_CLOCK"),
    ],
)
def test_clock_reversal_during_conversion_cannot_make_result_available(
    runtime: Runtime,
    invalid_clock: float,
    reason: str,
) -> None:
    coordinator, clock = runtime[3], runtime[4]
    start(runtime)

    def convert(*args: Any, **kwargs: Any):
        value = position_from_report(*args, **kwargs)
        clock.now = invalid_clock
        return value

    with patch(
        "navigation.runtime_availability.position_from_report", side_effect=convert
    ):
        result = available(coordinator)
    assert not result.available and result.reason == reason


def test_existing_adapter_inclusive_age_boundary_is_preserved(runtime: Runtime) -> None:
    start(runtime)
    age = runtime[4].now - 10.0
    result = available(runtime[3], age)
    assert result.available
    runtime[4].now += 0.001
    assert available(runtime[3], age).reason == "EXPIRED"
