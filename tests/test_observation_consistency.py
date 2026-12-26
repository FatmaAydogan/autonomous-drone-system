"""Invalid receipt metadata must not be promoted to healthy monitoring."""

from dataclasses import replace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from autonomy.execution_lifecycle import LifecycleEligibility
from autonomy.execution_review import ExecutionReview
from autonomy.flight_supervisor import FlightSupervisor, SafetyEvent, SafetyReport
from autonomy.mission_coordinator import (
    MissionCoordinator,
    MonitoringConfig,
    MonitoringIssue,
)
from autonomy.mission_manager import MissionManager, MissionState
from telemetry.flight_observation import FlightObservation, PositionSnapshot
from telemetry.observation_validation import observation_issues


def observation(**changes: Any) -> FlightObservation:
    return replace(
        FlightObservation(
            10, "GUIDED", True, 10, 5, position=PositionSnapshot(38, 29, 5, 1, 1, 10)
        ),
        **changes,
    )


@pytest.mark.parametrize("counter", ["invalid_messages", "foreign_messages"])
@pytest.mark.parametrize("bad", [None, False, 0.0, "0", -1])
def test_malformed_counters_cannot_report_healthy(counter: str, bad: Any) -> None:
    source = MagicMock()
    source.observe_flight.return_value = observation(**{counter: bad})
    report = FlightSupervisor(source, clock=lambda: 10).observe()
    assert SafetyEvent.INVALID_TELEMETRY in report.events
    assert report.operator_intervention_required


@pytest.mark.parametrize(
    "changes",
    [
        {"relative_altitude": 6},
        {"position_received_at": 9},
        {"position": "unvalidated"},
        {"heartbeat_received_at": -1, "position_received_at": -1, "position": None},
    ],
)
def test_inconsistent_or_negative_receipt_is_invalid(changes: dict[str, Any]) -> None:
    source = MagicMock()
    source.observe_flight.return_value = observation(**changes)
    report = FlightSupervisor(source, max_age=20, clock=lambda: 10).observe()
    assert SafetyEvent.INVALID_TELEMETRY in report.events
    assert SafetyEvent.RECEIPT_HEALTHY not in report.events


@pytest.mark.parametrize(
    "changes",
    [
        {"invalid_messages": False},
        {"foreign_messages": None},
        {"relative_altitude": 6},
        {"position_received_at": 9},
        {"position": "unvalidated"},
        {"flight_mode": None},
        {"armed": None},
    ],
)
def test_forged_healthy_label_cannot_bypass_snapshot_consistency(
    changes: dict[str, Any],
) -> None:
    manager = MissionManager()
    manager.prepare()
    source = MagicMock()
    supervisor = FlightSupervisor(source, clock=lambda: 10)
    coordinator = MissionCoordinator(manager, source, supervisor)
    report = SafetyReport(
        10, observation(**changes), (SafetyEvent.RECEIPT_HEALTHY,), False
    )
    with (
        patch("autonomy.mission_coordinator.time.monotonic", return_value=10),
        patch.object(supervisor, "observe", return_value=report),
    ):
        coordinator.start_monitoring(MonitoringConfig(1, 0.25, 0.25, 2))
        status = coordinator.monitoring_tick()
    assert status.issue is MonitoringIssue.INVALID_REPORT
    assert status.intervention_pending and not status.receipt_current
    assert manager.state is MissionState.READY
    assert source.mock_calls == []


def test_direct_eligibility_cannot_hide_existing_startup_gaps() -> None:
    value = LifecycleEligibility(ExecutionReview(10, ("MISSION_NOT_READY",)), (), 1)
    assert not value.software_preconditions_met
    assert not value.execution_enabled


@pytest.mark.parametrize("bad", [-1, True, float("nan"), float("inf"), 10**1000])
def test_invalid_observer_clock_never_yields_a_healthy_report(bad: Any) -> None:
    source = MagicMock()
    source.observe_flight.return_value = observation()
    report = FlightSupervisor(source, clock=lambda: bad).observe()
    assert report.events == (SafetyEvent.OBSERVER_ERROR,)
    assert report.operator_intervention_required


@pytest.mark.parametrize(
    "field,bad", [("latitude", float("nan")), ("received_at", -1), ("system_id", False)]
)
def test_corrupted_immutable_snapshot_is_revalidated(field: str, bad: Any) -> None:
    value = observation()
    assert value.position is not None
    object.__setattr__(value.position, field, bad)
    source = MagicMock()
    source.observe_flight.return_value = value
    report = FlightSupervisor(source, clock=lambda: 10).observe()
    assert SafetyEvent.INVALID_TELEMETRY in report.events


def test_valid_foreign_message_count_and_optional_snapshot_remain_supported() -> None:
    source = MagicMock()
    source.observe_flight.return_value = observation(position=None, foreign_messages=2)
    report = FlightSupervisor(source, clock=lambda: 10).observe()
    assert report.events == (SafetyEvent.RECEIPT_HEALTHY,)


def test_pure_validation_distinguishes_missing_from_claimed_healthy_state() -> None:
    value = observation(flight_mode=None, armed=None)
    assert observation_issues(value) == ()
    assert observation_issues(value, require_known_state=True) == (
        "FLIGHT_MODE",
        "ARMED_STATE",
    )
    bad: Any = object()
    with pytest.raises(TypeError):
        observation_issues(bad)
    invalid_flags: tuple[Any, ...] = (None, 0, "true")
    for invalid in invalid_flags:
        with pytest.raises(TypeError):
            observation_issues(value, require_known_state=invalid)
