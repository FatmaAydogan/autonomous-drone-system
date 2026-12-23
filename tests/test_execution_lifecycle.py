"""Deterministic advisory contracts with declared evidence and fake transports."""

import ast
from dataclasses import FrozenInstanceError, fields, replace
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from autonomy.execution_lifecycle import (
    EvidenceStatus,
    ExecutionEvidence,
    LifecycleEligibility,
    LifecycleEvent,
    review_execution_eligibility,
    review_lifecycle_event,
)
from autonomy.execution_review import ExecutionReviewRequirements, StartupEvidence
from autonomy.flight_supervisor import FlightSupervisor, SafetyEvent, SafetyReport
from autonomy.mission_coordinator import (
    MissionCoordinator,
    MonitoringConfig,
    MonitoringStatus,
)
from autonomy.mission_manager import MissionManager, MissionState
from navigation.arrival import has_reached_waypoint
from navigation.route import Route
from navigation.waypoint import Waypoint
from telemetry.flight_observation import FlightObservation, PositionSnapshot
from telemetry.ownership import TelemetryBusyError, TelemetryOwnership


def route() -> Route:
    value = Route()
    value.add_waypoint(Waypoint(38, 29, 5))
    return value


def evidence() -> ExecutionEvidence:
    return ExecutionEvidence(
        **{field.name: EvidenceStatus.VERIFIED for field in fields(ExecutionEvidence)}
    )


def monitoring() -> MonitoringStatus:
    observation = FlightObservation(
        10, "GUIDED", True, 10, 5, position=PositionSnapshot(38, 29, 5, 1, 1, 10)
    )
    return MonitoringStatus(
        enabled=True,
        in_progress=False,
        next_due_at=11,
        last_report=SafetyReport(
            10, observation, (SafetyEvent.RECEIPT_HEALTHY,), False
        ),
        valid_until=12,
        receipt_current=True,
        operator_intervention_required=False,
        issue=None,
        intervention_pending=False,
        first_incident=None,
        latest_incident=None,
        pending_issues=frozenset(),
        pending_safety_events=frozenset(),
        pending_incidents=(),
        last_acknowledgment=None,
    )


def assess(**changes: Any) -> LifecycleEligibility:
    options: dict[str, Any] = {
        "mission_state": MissionState.READY,
        "monitoring": monitoring(),
        "startup": StartupEvidence(True, True, True, True, 10),
        "now": 10.5,
        "route": route(),
        "evidence": evidence(),
    }
    options.update(changes)
    return review_execution_eligibility(
        ExecutionReviewRequirements(5, 0.1, 1, 1, 0.25, 1, 1), **options
    )


def test_synthetic_positive_evidence_never_authorizes_execution() -> None:
    result = assess()
    assert result.software_preconditions_met
    assert result.waypoint_count == 1
    assert not result.execution_enabled
    assert "MISSION_EXECUTION_NOT_IMPLEMENTED" in result.operational_blockers
    assert "ARRIVAL_COMPLETION_POLICY_UNAPPROVED" in result.operational_blockers


def test_missing_evidence_and_route_are_explicitly_unavailable() -> None:
    result = assess(evidence=None, route=None, startup=None)
    gaps = {gap.name: gap.status for gap in result.gaps}
    assert gaps["GPS_HEALTH"] is EvidenceStatus.UNAVAILABLE
    assert gaps["EKF_HEALTH"] is EvidenceStatus.UNAVAILABLE
    assert gaps["ROUTE"] is EvidenceStatus.UNAVAILABLE
    assert gaps["CONNECTION_OWNERSHIP"] is EvidenceStatus.UNVERIFIED
    assert "STARTUP_EVIDENCE_MISSING" in gaps
    assert not result.software_preconditions_met
    assert not result.execution_enabled


@pytest.mark.parametrize("field", [f.name for f in fields(ExecutionEvidence)])
@pytest.mark.parametrize("status", list(EvidenceStatus))
def test_every_evidence_status_is_preserved(field: str, status: EvidenceStatus) -> None:
    result = assess(evidence=replace(evidence(), **{field: status}))
    gaps = {gap.name: gap.status for gap in result.gaps}
    if status is EvidenceStatus.VERIFIED:
        assert field.upper() not in gaps
    else:
        assert gaps[field.upper()] is status
        assert not result.software_preconditions_met
    assert not result.execution_enabled


@pytest.mark.parametrize("bad", [None, True, "verified", 1])
def test_evidence_does_not_accept_truthy_or_unknown_statuses(bad: Any) -> None:
    with pytest.raises(TypeError):
        ExecutionEvidence(gps_health=bad)


@pytest.mark.parametrize("state", list(MissionState))
def test_start_review_respects_all_existing_states(state: MissionState) -> None:
    result = assess(mission_state=state)
    assert ("MISSION_NOT_READY" in {gap.name for gap in result.gaps}) == (
        state is not MissionState.READY
    )
    assert not result.execution_enabled


@pytest.mark.parametrize("now", [9.5, 11.01, 12])
def test_future_or_stale_receipts_never_become_eligibility(now: float) -> None:
    result = assess(now=now)
    assert not result.software_preconditions_met
    assert not result.execution_enabled


@pytest.mark.parametrize(
    "changes",
    [
        {"flight_mode": "RTL"},
        {"armed": False},
        {"invalid_messages": 1},
        {"heartbeat_received_at": None},
        {"position": None},
        {"relative_altitude": float("nan")},
        {"position_received_at": 9},
    ],
)
def test_incorrect_or_unavailable_telemetry_is_reported(
    changes: dict[str, Any],
) -> None:
    status = monitoring()
    report = status.last_report
    assert report is not None and report.observation is not None
    changed = replace(report, observation=replace(report.observation, **changes))
    result = assess(monitoring=replace(status, last_report=changed))
    assert not result.software_preconditions_met
    assert not result.execution_enabled


def test_empty_route_and_mutated_waypoint_are_rejected_without_mutation() -> None:
    empty = assess(route=Route())
    assert empty.waypoint_count == 0
    assert any(gap.name == "ROUTE_EMPTY" for gap in empty.gaps)
    targets = route()
    target = targets.get_waypoints()[0]
    target.relative_altitude_m = -1
    invalid = assess(route=targets)
    assert any(
        gap.name == "ROUTE" and gap.status is EvidenceStatus.FAILED
        for gap in invalid.gaps
    )
    assert target.relative_altitude_m == -1
    assert not invalid.execution_enabled


@pytest.mark.parametrize(
    "changes",
    [
        {"cancellation_requested": True},
        {"shutdown_requested": True},
        {"intervention_pending": True},
        {"operator_intervention_required": True},
    ],
)
def test_stop_and_operator_flags_are_never_acknowledged(
    changes: dict[str, Any],
) -> None:
    status = replace(monitoring(), **changes)
    before = status
    result = assess(monitoring=status)
    assert not result.software_preconditions_met
    assert status == before


def test_recovery_conflict_blocks_eligibility() -> None:
    result = assess(recovery_in_progress=True)
    assert "RECOVERY_IN_PROGRESS" in {gap.name for gap in result.gaps}
    assert not result.software_preconditions_met


@pytest.mark.parametrize("event", list(LifecycleEvent))
@pytest.mark.parametrize("state", list(MissionState))
def test_event_state_matrix_is_advisory_and_deterministic(
    event: LifecycleEvent, state: MissionState
) -> None:
    result = review_lifecycle_event(
        event, state, recovery_in_progress=False, intervention_pending=False
    )
    repeated = review_lifecycle_event(
        event, state, recovery_in_progress=False, intervention_pending=False
    )
    assert result == repeated
    assert result.mission_state is state
    assert not result.transition_applied and not result.execution_enabled
    assert result.state_compatible == (
        "INCOMPATIBLE_MISSION_STATE" not in result.diagnostics
    )
    if event is LifecycleEvent.PREPARATION:
        assert result.state_compatible == (state is MissionState.IDLE)
    elif event is LifecycleEvent.EXECUTION_REQUEST:
        assert result.state_compatible == (state is MissionState.READY)
        assert "MISSION_EXECUTION_UNSUPPORTED" in result.diagnostics
    elif event in (
        LifecycleEvent.ARRIVAL_VERIFICATION,
        LifecycleEvent.WAYPOINT_PROGRESSION,
        LifecycleEvent.MISSION_COMPLETION,
    ):
        assert result.state_compatible == (state is MissionState.RUNNING)
        assert "PROPOSED_EXECUTION_CONTRACT_UNAPPROVED" in result.diagnostics
    elif event in (LifecycleEvent.SHUTDOWN, LifecycleEvent.OPERATOR_INTERVENTION):
        assert result.state_compatible
    else:
        assert result.state_compatible == (
            state in (MissionState.READY, MissionState.RUNNING)
        )
    if event in (LifecycleEvent.CANCELLATION, LifecycleEvent.SHUTDOWN):
        expected = (
            "OPERATOR_INTERVENTION_REQUIRED"
            if state is MissionState.RUNNING
            else "ARM_HISTORY_UNVERIFIED_USE_EXISTING_LIFECYCLE_API"
        )
        assert expected in result.diagnostics


@pytest.mark.parametrize("event", list(LifecycleEvent))
def test_conflicts_remain_visible_for_every_event(event: LifecycleEvent) -> None:
    result = review_lifecycle_event(
        event, MissionState.READY, recovery_in_progress=True, intervention_pending=True
    )
    assert "RECOVERY_ALREADY_IN_PROGRESS" in result.diagnostics
    assert "OPERATOR_INTERVENTION_PENDING" in result.diagnostics
    assert not result.transition_applied


@pytest.mark.parametrize("bad", [None, True, "shutdown", 1])
def test_invalid_event_and_state_types_fail_explicitly(bad: Any) -> None:
    with pytest.raises(TypeError):
        review_lifecycle_event(
            bad,
            MissionState.READY,
            recovery_in_progress=False,
            intervention_pending=False,
        )
    with pytest.raises(TypeError):
        review_lifecycle_event(
            LifecycleEvent.SHUTDOWN,
            bad,
            recovery_in_progress=False,
            intervention_pending=False,
        )
    if not isinstance(bad, bool):
        with pytest.raises(TypeError):
            review_lifecycle_event(
                LifecycleEvent.SHUTDOWN,
                MissionState.READY,
                recovery_in_progress=bad,
                intervention_pending=False,
            )


def test_repeated_review_does_not_mutate_or_acquire_external_ownership() -> None:
    targets = route()
    original = targets.get_waypoints()
    ownership = TelemetryOwnership()
    with ownership.claim("external-reader"):
        result = assess(route=targets)
        assert assess(route=targets) == result
        with pytest.raises(TelemetryBusyError), ownership.claim("other-reader"):
            pass
    assert targets.get_waypoints() == original
    field = "waypoint_count"
    with pytest.raises(FrozenInstanceError):
        setattr(result, field, 99)


def test_integration_reuses_monitoring_and_navigation_without_enabling_start() -> None:
    manager = MissionManager()
    manager.prepare()
    controller = MagicMock()
    report = monitoring().last_report
    assert report is not None
    controller.observe_flight.return_value = report.observation
    coordinator = MissionCoordinator(
        manager, controller, FlightSupervisor(controller, clock=lambda: 10)
    )
    with patch("autonomy.mission_coordinator.time.monotonic", return_value=10):
        coordinator.start_monitoring(MonitoringConfig(1, 0.25, 0.25, 2))
        status = coordinator.monitoring_tick()
        calls = list(controller.mock_calls)
        result = assess(monitoring=status)
        assert result.software_preconditions_met
        assert has_reached_waypoint(38, 29, 5, route().get_waypoints()[0], 1, 0.1)
        proposal = review_lifecycle_event(
            LifecycleEvent.MISSION_COMPLETION,
            MissionState.RUNNING,
            recovery_in_progress=False,
            intervention_pending=False,
        )
        assert not proposal.transition_applied
        with pytest.raises(NotImplementedError):
            coordinator.start_mission(5)
        assert controller.mock_calls == calls
        assert coordinator.monitoring_status == status
    assert manager.state is MissionState.READY and manager.failure_reason is None


def test_new_contract_module_has_no_transport_clock_or_mission_operation() -> None:
    path = Path(__file__).resolve().parents[1] / "autonomy/execution_lifecycle.py"
    forbidden = {
        "arm",
        "takeoff",
        "land",
        "disarm",
        "start",
        "start_mission",
        "complete",
        "cancel",
        "fail",
        "shutdown",
        "connect",
        "recover_landing",
        "_run_recovery",
        "recv_match",
        "mavlink_connection",
        "monotonic",
        "observe",
        "observe_flight",
        "monitoring_tick",
        "acknowledge_monitoring",
        "claim",
        "open",
        "Thread",
    }
    tree = ast.parse(path.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = (
                node.func.id
                if isinstance(node.func, ast.Name)
                else getattr(node.func, "attr", None)
            )
            assert name not in forbidden
        assert not isinstance(node, (ast.While, ast.AsyncFunctionDef))
