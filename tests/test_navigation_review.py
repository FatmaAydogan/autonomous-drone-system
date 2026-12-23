"""Pure route mutation, timing and provenance contracts; no navigation control."""

import ast
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from typing import Any

import pytest

from autonomy.flight_supervisor import SafetyEvent, SafetyReport
from autonomy.mission_coordinator import MonitoringStatus
from autonomy.mission_manager import MissionState
from integration.navigation_review import (
    ArrivalAssessment,
    ArrivalReviewRequirements,
    RouteSnapshot,
    capture_route,
    review_arrival,
)
from landing_interfaces.exchange import ClockDomain, ReferenceFrame
from navigation.route import Route
from navigation.waypoint import Waypoint
from telemetry.flight_observation import FlightObservation, PositionSnapshot


def requirements() -> ArrivalReviewRequirements:
    return ArrivalReviewRequirements(
        1,
        0.25,
        1,
        0.1,
        1,
        1,
        ClockDomain("local", "synthetic-session"),
        ReferenceFrame(
            "global-home", "synthetic-agreement", "home-A", ("lat", "lon", "alt")
        ),
    )


def route() -> Route:
    value = Route()
    value.add_waypoint(Waypoint(38, 29, 5))
    return value


def monitoring() -> MonitoringStatus:
    observation = FlightObservation(
        10, "GUIDED", True, 10, 5, position=PositionSnapshot(38, 29, 5, 1, 1, 10)
    )
    return MonitoringStatus(
        True,
        False,
        11,
        SafetyReport(10, observation, (SafetyEvent.RECEIPT_HEALTHY,), False),
        12,
        True,
        False,
        None,
        False,
        None,
        None,
        frozenset(),
        frozenset(),
        (),
        None,
    )


def assess(**changes: Any) -> ArrivalAssessment:
    targets = route()
    config = requirements()
    options: dict[str, Any] = {
        "mission_state": MissionState.READY,
        "monitoring": monitoring(),
        "route": targets,
        "expected_route": capture_route(targets),
        "waypoint_index": 0,
        "now": 10.5,
        "declared_clock": config.receipt_clock,
        "declared_frame": config.frame,
        "deadline": 11.0,
        "recovery_in_progress": False,
    }
    options.update(changes)
    return review_arrival(config, **options)


def test_positive_proximity_is_never_confirmed_arrival_or_execution() -> None:
    result = assess()
    assert result.available and result.proximity_met is True
    assert not result.arrival_confirmed and not result.execution_enabled
    assert not result.source_age_verified
    assert result.uncertainties == (
        "SOURCE_GENERATION_AGE_UNVERIFIED",
        "ARRIVAL_STABILITY_UNVERIFIED",
    )


@pytest.mark.parametrize(
    "field",
    [
        "max_receipt_age_s",
        "horizontal_tolerance_m",
        "altitude_tolerance_m",
        "max_schedule_lateness_s",
    ],
)
@pytest.mark.parametrize("bad", [True, -1, float("nan"), float("inf"), 10**1000])
def test_invalid_configuration_is_not_a_tolerance_policy(field: str, bad: Any) -> None:
    with pytest.raises(ValueError):
        replace(requirements(), **{field: bad})


@pytest.mark.parametrize("field", ["expected_system", "expected_component"])
@pytest.mark.parametrize("bad", [True, 0, 256, "1"])
def test_invalid_source_configuration_is_rejected(field: str, bad: Any) -> None:
    with pytest.raises(ValueError):
        replace(requirements(), **{field: bad})


@pytest.mark.parametrize("now,timeout", [(10.99, False), (11, True), (11.01, True)])
def test_explicit_deadline_boundary_never_promotes_late_proximity(
    now: float, timeout: bool
) -> None:
    value = assess(now=now)
    assert value.timed_out is timeout
    assert ("ARRIVAL_DEADLINE_EXPIRED" in value.blockers) is timeout
    if timeout:
        assert not value.available and value.proximity_met is None


def test_no_deadline_remains_uncertain_without_inventing_a_timeout() -> None:
    value = assess(deadline=None)
    assert value.proximity_met
    assert "ARRIVAL_DEADLINE_UNSPECIFIED" in value.uncertainties
    assert not value.arrival_confirmed and not value.timed_out


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"route": None}, "ROUTE_UNAVAILABLE"),
        ({"route": Route()}, "ROUTE_EMPTY"),
        ({"expected_route": None}, "ROUTE_BASELINE_UNVERIFIED"),
        ({"waypoint_index": 1}, "WAYPOINT_INDEX_OUT_OF_RANGE"),
        ({"declared_clock": None}, "RECEIPT_CLOCK_UNVERIFIED"),
        ({"declared_frame": None}, "FRAME_UNVERIFIED"),
        (
            {"declared_clock": ClockDomain("local", "reset-session")},
            "RECEIPT_CLOCK_MISMATCH",
        ),
        (
            {
                "declared_frame": ReferenceFrame(
                    "global-home",
                    "synthetic-agreement",
                    "home-B",
                    ("lat", "lon", "alt"),
                )
            },
            "FRAME_MISMATCH",
        ),
        ({"recovery_in_progress": True}, "RECOVERY_IN_PROGRESS"),
    ],
)
def test_unavailable_or_incompatible_evidence_is_structured(
    changes: dict[str, Any], reason: str
) -> None:
    value = assess(**changes)
    assert reason in value.blockers
    assert value.position is None and value.proximity_met is None


@pytest.mark.parametrize("mutation", ["coordinate", "membership", "invalid", "order"])
def test_route_mutation_is_detected_without_mutating_original(mutation: str) -> None:
    targets = route()
    targets.add_waypoint(Waypoint(39, 30, 6))
    baseline = capture_route(targets)
    if mutation == "coordinate":
        targets.get_waypoints()[0].latitude = 39
    elif mutation == "membership":
        targets.add_waypoint(Waypoint(40, 31, 7))
    elif mutation == "invalid":
        targets.get_waypoints()[0].longitude = float("nan")
    else:
        values = targets.get_waypoints()
        targets = Route()
        targets.add_waypoint(values[1])
        targets.add_waypoint(values[0])
    value = assess(route=targets, expected_route=baseline)
    assert (
        "ROUTE_INVALID" if mutation == "invalid" else "ROUTE_CHANGED"
    ) in value.blockers
    assert baseline.values == ((38, 29, 5), (39, 30, 6))


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"shutdown_requested": True}, "SHUTDOWN"),
        ({"cancellation_requested": True}, "CANCELLED"),
        ({"intervention_pending": True}, "OPERATOR_INTERVENTION_PENDING"),
        ({"enabled": False}, "MONITORING_UNAVAILABLE"),
        ({"in_progress": True}, "MONITORING_UNAVAILABLE"),
        ({"valid_until": 10.5}, "MONITORING_EXPIRED"),
        ({"next_due_at": 10}, "MONITORING_SCHEDULE_OVERDUE"),
        ({"last_report": None}, "REPORT_UNAVAILABLE"),
    ],
)
def test_monitoring_and_cached_status_never_override_lifecycle(
    changes: dict[str, Any], reason: str
) -> None:
    status = replace(monitoring(), **changes)
    value = assess(monitoring=status)
    assert reason in value.blockers
    assert not value.available


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"heartbeat_received_at": 9}, "TELEMETRY_NOT_CURRENT"),
        ({"position": None}, "POSITION_UNAVAILABLE"),
        ({"relative_altitude": 6}, "OBSERVATION_INVALID"),
        ({"invalid_messages": False}, "OBSERVATION_INVALID"),
        ({"armed": None}, "OBSERVATION_INVALID"),
        ({"flight_mode": None}, "OBSERVATION_INVALID"),
        ({"heartbeat_received_at": 10.1}, "REPORT_PREDATES_TELEMETRY"),
        (
            {"position": PositionSnapshot(38, 29, 5, 2, 1, 10)},
            "POSITION_SOURCE_MISMATCH",
        ),
    ],
)
def test_receipt_source_and_position_consistency_are_checked(
    change: dict[str, Any], reason: str
) -> None:
    status = monitoring()
    report = status.last_report
    assert report is not None and report.observation is not None
    status = replace(
        status,
        last_report=replace(report, observation=replace(report.observation, **change)),
    )
    assert reason in assess(monitoring=status).blockers


@pytest.mark.parametrize("state", list(MissionState))
def test_lifecycle_compatibility_never_applies_a_transition(
    state: MissionState,
) -> None:
    value = assess(mission_state=state)
    assert ("MISSION_STATE_INCOMPATIBLE" not in value.blockers) == (
        state in (MissionState.READY, MissionState.RUNNING)
    )
    assert value.mission_state is state
    assert not value.execution_enabled


@pytest.mark.parametrize(
    "field,bad",
    [
        ("now", True),
        ("now", -1),
        ("deadline", float("nan")),
        ("waypoint_index", True),
        ("waypoint_index", -1),
        ("recovery_in_progress", 1),
        ("route", object()),
        ("declared_clock", "local"),
    ],
)
def test_invalid_api_inputs_fail_explicitly(field: str, bad: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        assess(**{field: bad})


def test_duplicate_assessment_is_immutable_and_preserves_route() -> None:
    targets = route()
    snapshot = capture_route(targets)
    value = assess(route=targets, expected_route=snapshot)
    assert assess(route=targets, expected_route=snapshot) == value
    assert capture_route(targets) == snapshot
    field = "values"
    with pytest.raises(FrozenInstanceError):
        setattr(snapshot, field, ())
    malformed: Any = ((38, 29),)
    with pytest.raises(TypeError):
        RouteSnapshot(malformed)


def test_adapter_has_no_clock_reader_worker_or_controller_call() -> None:
    path = Path(__file__).resolve().parents[1] / "integration/navigation_review.py"
    forbidden = {
        "monotonic",
        "recv_match",
        "read_position",
        "mavlink_connection",
        "Thread",
        "start_mission",
        "arm",
        "takeoff",
        "land",
        "disarm",
        "monitoring_tick",
        "acknowledge_monitoring",
        "wait_until_waypoint_reached",
    }
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Call):
            name = (
                node.func.id
                if isinstance(node.func, ast.Name)
                else getattr(node.func, "attr", None)
            )
            assert name not in forbidden
        assert not isinstance(node, (ast.While, ast.AsyncFunctionDef))

@pytest.mark.parametrize(
    ("at_second_target", "waypoint_index", "expected_proximity"),
    [
        (False, 0, True),
        (False, 1, False),
        (True, 0, False),
        (True, 1, True),
    ],
)
def test_selected_waypoint_controls_proximity(
    at_second_target: bool,
    waypoint_index: int,
    expected_proximity: bool,
) -> None:
    targets = Route()
    targets.add_waypoint(Waypoint(38.0, 29.0, 5.0))
    targets.add_waypoint(Waypoint(38.0001, 29.0001, 6.0))
    baseline = capture_route(targets)

    if at_second_target:
        latitude, longitude, altitude = 38.0001, 29.0001, 6.0
    else:
        latitude, longitude, altitude = 38.0, 29.0, 5.0

    position = PositionSnapshot(
        latitude,
        longitude,
        altitude,
        1,
        1,
        10.0,
    )
    status = monitoring()
    report = status.last_report
    assert report is not None
    assert report.observation is not None

    observation = replace(
        report.observation,
        relative_altitude=altitude,
        position_received_at=10.0,
        position=position,
    )
    status = replace(
        status,
        last_report=replace(report, observation=observation),
    )

    result = assess(
        monitoring=status,
        route=targets,
        expected_route=baseline,
        waypoint_index=waypoint_index,
    )

    assert result.blockers == ()
    assert result.available
    assert result.proximity_met is expected_proximity
    assert result.waypoint_index == waypoint_index
    assert result.position is position
    assert not result.arrival_confirmed
    assert not result.execution_enabled
    assert capture_route(targets) == baseline
