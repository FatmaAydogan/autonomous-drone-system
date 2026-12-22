"""Passive Step 9 review with immutable snapshots and deterministic clocks."""

import ast
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from autonomy.execution_review import (
    ExecutionReview,
    ExecutionReviewRequirements,
    StartupEvidence,
    review_execution_preconditions,
)
from autonomy.flight_supervisor import FlightSupervisor, SafetyEvent
from autonomy.mission_coordinator import (
    MissionCoordinator,
    MonitoringConfig,
    MonitoringStatus,
    RecoveryReport,
)
from autonomy.mission_manager import MissionManager, MissionState
from telemetry.flight_observation import FlightObservation, PositionSnapshot
from telemetry.ownership import TelemetryOwnership


def requirements() -> ExecutionReviewRequirements:
    # Synthetic review budgets only; not operational limits.
    return ExecutionReviewRequirements(5, 0.1, 1, 1, 0.25, 1, 1)


def startup() -> StartupEvidence:
    return StartupEvidence(True, True, True, True, 10)


def runtime() -> tuple[MissionManager, MagicMock, MissionCoordinator, MonitoringStatus]:
    manager = MissionManager()
    manager.prepare()
    controller = MagicMock()
    controller.observe_flight.return_value = FlightObservation(
        10,
        "GUIDED",
        True,
        10,
        5,
        position=PositionSnapshot(38, 29, 5, 1, 1, 10),
    )
    supervisor = FlightSupervisor(controller, clock=lambda: 10)
    coordinator = MissionCoordinator(manager, controller, supervisor)
    with patch("autonomy.mission_coordinator.time.monotonic", return_value=10):
        coordinator.start_monitoring(MonitoringConfig(1, 0.25, 0.25, 2))
        status = coordinator.monitoring_tick()
    return manager, controller, coordinator, status


def assess(**changes: Any) -> ExecutionReview:
    options: dict[str, Any] = {
        "mission_state": MissionState.READY,
        "monitoring": runtime()[3],
        "startup": startup(),
        "now": 10.5,
    }
    options.update(changes)
    return review_execution_preconditions(requirements(), **options)


def test_positive_software_review_never_enables_execution_or_calls_controller() -> None:
    manager, controller, coordinator, status = runtime()
    calls = list(controller.mock_calls)
    ownership = TelemetryOwnership()
    with ownership.claim("other-reader"):
        result = assess(monitoring=status, mission_state=manager.state)
    assert result.software_preconditions_met
    assert not result.execution_enabled
    assert result.operational_blockers == (
        "MISSION_EXECUTION_NOT_IMPLEMENTED",
        "ACTIVE_FLIGHT_POLICY_UNAPPROVED",
        "SITL_EXECUTION_VERIFICATION_MISSING",
        "SOURCE_GENERATION_AGE_UNVERIFIED",
    )
    assert controller.mock_calls == calls
    assert manager.state is MissionState.READY
    assert not coordinator.cancellation_requested


@pytest.mark.parametrize(
    "field",
    [
        "target_altitude_m",
        "altitude_tolerance_m",
        "max_startup_age_s",
        "max_telemetry_age_s",
        "max_schedule_lateness_s",
    ],
)
@pytest.mark.parametrize(
    "bad", [None, True, "1", -1, float("nan"), float("inf"), 10**1000, -(10**1000)]
)
def test_invalid_requirement_numbers_rejected(field: str, bad: Any) -> None:
    with pytest.raises(ValueError):
        replace(requirements(), **{field: bad})


@pytest.mark.parametrize("field", ["expected_system", "expected_component"])
@pytest.mark.parametrize("bad", [None, True, 0, 256, 1.5, "1"])
def test_invalid_expected_source_identity(field: str, bad: Any) -> None:
    with pytest.raises(ValueError):
        replace(requirements(), **{field: bad})


@pytest.mark.parametrize(
    "field",
    ["guided_confirmed", "arm_confirmed", "takeoff_accepted", "altitude_confirmed"],
)
def test_declared_startup_verifications_are_all_required(field: str) -> None:
    result = assess(startup=replace(startup(), **{field: False}))
    assert field.upper() + "_MISSING" in result.unmet_preconditions
    assert not result.software_preconditions_met and not result.execution_enabled


@pytest.mark.parametrize(
    "field",
    ["guided_confirmed", "arm_confirmed", "takeoff_accepted", "altitude_confirmed"],
)
@pytest.mark.parametrize("bad", [None, 1, "true"])
def test_startup_verifications_are_strict_booleans(field: str, bad: Any) -> None:
    with pytest.raises(TypeError):
        replace(startup(), **{field: bad})


@pytest.mark.parametrize("bad", [None, True, -1, float("nan"), float("inf"), 10**1000])
def test_invalid_startup_timestamp_and_now(bad: Any) -> None:
    with pytest.raises(ValueError):
        replace(startup(), verified_at=bad)
    with pytest.raises(ValueError):
        assess(now=bad)


@pytest.mark.parametrize("state", list(MissionState))
def test_only_ready_is_a_candidate_without_changing_any_state(
    state: MissionState,
) -> None:
    result = assess(mission_state=state)
    assert ("MISSION_NOT_READY" in result.unmet_preconditions) == (
        state is not MissionState.READY
    )
    assert not result.execution_enabled


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("shutdown_requested", True, "SHUTDOWN_REQUESTED"),
        ("cancellation_requested", True, "CANCELLATION_REQUESTED"),
        ("operator_intervention_required", True, "OPERATOR_INTERVENTION_PENDING"),
        ("intervention_pending", True, "OPERATOR_INTERVENTION_PENDING"),
        ("enabled", False, "SUPERVISION_NOT_ACTIVE"),
        ("in_progress", True, "SUPERVISION_NOT_ACTIVE"),
        ("receipt_current", False, "SUPERVISION_NOT_CURRENT"),
        ("valid_until", 10.5, "SUPERVISION_NOT_CURRENT"),
        ("valid_until", float("nan"), "SUPERVISION_NOT_CURRENT"),
        ("next_due_at", 10, "SUPERVISION_SCHEDULE_OVERDUE"),
        ("next_due_at", None, "SUPERVISION_SCHEDULE_OVERDUE"),
        ("last_report", None, "SAFETY_REPORT_MISSING"),
    ],
)
def test_monitoring_and_lifecycle_preconditions(
    field: str, value: Any, reason: str
) -> None:
    status = replace(runtime()[3], **{field: value})
    result = assess(monitoring=status)
    assert reason in result.unmet_preconditions and not result.execution_enabled


def test_recovery_and_startup_missing_are_explicit_blockers() -> None:
    result = assess(
        startup=None,
        recovery_in_progress=True,
        last_recovery=RecoveryReport(1, False, "synthetic failure"),
    )
    assert {
        "STARTUP_EVIDENCE_MISSING",
        "RECOVERY_IN_PROGRESS",
        "RECOVERY_UNCONFIRMED",
    } <= set(result.unmet_preconditions)


def test_old_or_future_startup_cannot_be_rejuvenated_by_fresh_telemetry() -> None:
    assert (
        "STARTUP_EVIDENCE_NOT_CURRENT"
        in assess(startup=replace(startup(), verified_at=8)).unmet_preconditions
    )
    value = assess(startup=replace(startup(), verified_at=11))
    assert "STARTUP_EVIDENCE_NOT_CURRENT" in value.unmet_preconditions
    assert "HEARTBEAT_PREDATES_STARTUP_VERIFICATION" in value.unmet_preconditions


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"flight_mode": "RTL"}, "GUIDED_MODE_NOT_CURRENT"),
        ({"flight_mode": "LAND"}, "GUIDED_MODE_NOT_CURRENT"),
        ({"armed": False}, "ARM_STATE_NOT_CURRENT"),
        ({"armed": None}, "ARM_STATE_NOT_CURRENT"),
        ({"heartbeat_received_at": None}, "HEARTBEAT_NOT_CURRENT"),
        ({"position_received_at": 13}, "POSITION_NOT_CURRENT"),
        ({"heartbeat_received_at": 10.25}, "HEARTBEAT_AFTER_REPORT"),
        ({"heartbeat_received_at": 10**1000}, "HEARTBEAT_NOT_CURRENT"),
        ({"invalid_messages": 1}, "INVALID_TELEMETRY"),
        ({"invalid_messages": True}, "INVALID_TELEMETRY"),
        ({"position": None}, "VALIDATED_POSITION_MISSING"),
        ({"relative_altitude": 7}, "POSITION_SNAPSHOT_INCONSISTENT"),
    ],
)
def test_current_flight_state_and_snapshot_integrity(
    changes: dict[str, Any], reason: str
) -> None:
    status = runtime()[3]
    report = status.last_report
    assert report is not None and report.observation is not None
    updated = replace(report, observation=replace(report.observation, **changes))
    assert (
        reason
        in assess(monitoring=replace(status, last_report=updated)).unmet_preconditions
    )


def test_position_source_and_altitude_tolerance_checked_independently() -> None:
    status = runtime()[3]
    report = status.last_report
    assert report is not None and report.observation is not None
    original = report.observation.position
    assert original is not None
    position = replace(original, system_id=2, relative_altitude_m=5.2)
    observation = replace(report.observation, position=position, relative_altitude=5.2)
    value = assess(
        monitoring=replace(status, last_report=replace(report, observation=observation))
    )
    assert {"POSITION_SOURCE_MISMATCH", "TARGET_ALTITUDE_NOT_CONFIRMED"} <= set(
        value.unmet_preconditions
    )


@pytest.mark.parametrize("time", [10.75, 11.0])
def test_inclusive_age_boundary_does_not_expire_early(time: float) -> None:
    assert assess(now=time).software_preconditions_met


def test_unhealthy_or_malformed_safety_report_never_becomes_permission() -> None:
    status = runtime()[3]
    report = status.last_report
    assert report is not None
    for changed in (
        replace(report, observed_at=float("nan")),
        replace(
            report,
            events=(SafetyEvent.CONNECTION_LOST,),
            operator_intervention_required=True,
        ),
        replace(report, observation=None),
    ):
        result = assess(monitoring=replace(status, last_report=changed))
        assert not result.software_preconditions_met and not result.execution_enabled


def test_newer_healthy_receipt_does_not_acknowledge_pending_incident() -> None:
    manager, controller, coordinator, _ = runtime()
    with patch("autonomy.mission_coordinator.time.monotonic", return_value=11):
        controller.observe_flight.side_effect = ConnectionError("synthetic")
        coordinator.monitoring_tick()
    controller.observe_flight.side_effect = None
    controller.observe_flight.return_value = FlightObservation(
        12, "GUIDED", True, 12, 5, position=PositionSnapshot(38, 29, 5, 1, 1, 12)
    )
    with patch("autonomy.mission_coordinator.time.monotonic", return_value=12):
        status = coordinator.monitoring_tick()
    calls = list(controller.mock_calls)
    value = assess(
        monitoring=status, startup=replace(startup(), verified_at=12), now=12
    )
    assert "OPERATOR_INTERVENTION_PENDING" in value.unmet_preconditions
    assert "PENDING_SAFETY_INCIDENTS" in value.unmet_preconditions
    assert controller.mock_calls == calls and manager.state is MissionState.READY


def test_review_models_are_immutable_and_have_no_authority_switch() -> None:
    value = assess()
    for item, field in (
        (requirements(), "target_altitude_m"),
        (startup(), "verified_at"),
        (value, "checked_at"),
    ):
        with pytest.raises(FrozenInstanceError):
            setattr(item, field, 0)
    assert not ExecutionReview(10, ()).execution_enabled


def test_passive_review_has_no_clock_io_thread_or_mission_call() -> None:
    path = Path(__file__).resolve().parents[1] / "autonomy/execution_review.py"
    forbidden = {
        "start",
        "start_mission",
        "complete",
        "arm",
        "takeoff",
        "land",
        "disarm",
        "recover_landing",
        "recv_match",
        "mavlink_connection",
        "monotonic",
        "observe",
        "monitoring_tick",
        "acknowledge_monitoring",
        "open",
    }
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Call):
            name = (
                node.func.id
                if isinstance(node.func, ast.Name)
                else getattr(node.func, "attr", None)
            )
            assert name not in forbidden
        if isinstance(node, (ast.While, ast.AsyncFunctionDef)):
            pytest.fail("Review must not run an acquisition/control loop")
