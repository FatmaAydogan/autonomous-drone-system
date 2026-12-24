"""Passive receipt-sequence tests; no transport or flight commands."""

from dataclasses import replace

import pytest

from autonomy.flight_supervisor import SafetyEvent, SafetyReport
from autonomy.mission_coordinator import MonitoringStatus
from autonomy.mission_manager import MissionState
from integration.navigation_review import (
    ArrivalReviewRequirements,
    capture_route,
)
from integration.proximity_sequence import (
    ProximitySequence,
    ProximitySequencePolicy,
)
from landing_interfaces.exchange import ClockDomain, ReferenceFrame
from navigation.route import Route
from navigation.waypoint import Waypoint
from telemetry.flight_observation import FlightObservation, PositionSnapshot


@pytest.fixture
def runtime():
    requirements = ArrivalReviewRequirements(
        max_receipt_age_s=1.0,
        max_schedule_lateness_s=0.25,
        horizontal_tolerance_m=2.0,
        altitude_tolerance_m=0.5,
        expected_system=1,
        expected_component=1,
        receipt_clock=ClockDomain("local", "synthetic-sequence"),
        frame=ReferenceFrame(
            "global-home",
            "synthetic-agreement",
            "home-A",
            ("lat", "lon", "alt"),
        ),
    )

    route = Route()
    route.add_waypoint(Waypoint(38.0, 29.0, 5.0))

    sequence = ProximitySequence(
        requirements=requirements,
        policy=ProximitySequencePolicy(
            dwell_s=3.0,
            minimum_samples=7,
            maximum_gap_s=1.0,
        ),
        route=capture_route(route),
        waypoint_index=0,
        deadline=30.0,
    )
    return requirements, route, sequence


def status(now, *, receipt=None, latitude=38.0, system_id=1):
    if receipt is None:
        receipt = now

    position = PositionSnapshot(
        latitude, 29.0, 5.0, system_id, 1, receipt
    )
    observation = FlightObservation(
        heartbeat_received_at=now,
        flight_mode="GUIDED",
        armed=True,
        position_received_at=receipt,
        relative_altitude=5.0,
        position=position,
    )
    report = SafetyReport(
        now,
        observation,
        (SafetyEvent.RECEIPT_HEALTHY,),
        False,
    )
    return MonitoringStatus(
        True,
        False,
        now + 0.5,
        report,
        now + 1.0,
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


def update(runtime, now, *, monitoring=None, **changes):
    requirements, route, sequence = runtime
    options = {
        "mission_state": MissionState.READY,
        "monitoring": status(now) if monitoring is None else monitoring,
        "route": route,
        "now": now,
        "declared_clock": requirements.receipt_clock,
        "declared_frame": requirements.frame,
        "recovery_in_progress": False,
    }
    options.update(changes)
    return sequence.update(**options)


def test_seven_receipts_over_three_seconds_produce_only_passive_evidence(
    runtime,
):
    for index in range(7):
        result = update(runtime, 10.0 + index * 0.5)
        assert result.sequence_met is (index == 6)

    assert result.sample_count == 7
    assert result.receipt_span_s == 3.0
    assert result.reason == "LOCAL_PROXIMITY_SEQUENCE_MET"
    assert not result.arrival_confirmed
    assert not result.execution_enabled
    assert not result.source_age_verified


def test_sample_count_alone_does_not_satisfy_dwell(runtime):
    for index in range(7):
        result = update(runtime, 10.0 + index * 0.1)

    assert result.sample_count == 7
    assert result.receipt_span_s < 3.0
    assert not result.sequence_met


def test_cached_receipt_is_not_counted_again(runtime):
    update(runtime, 10.0)
    result = update(
        runtime,
        10.5,
        monitoring=status(10.5, receipt=10.0),
    )

    assert result.sample_count == 1
    assert result.reason == "NO_NEW_LOCAL_RECEIPT"
    assert not result.sequence_met


def test_long_gap_starts_a_new_sequence(runtime):
    update(runtime, 10.0)
    update(runtime, 10.5)
    result = update(runtime, 11.6)

    assert result.sample_count == 1
    assert result.receipt_span_s == 0.0
    assert not result.sequence_met


def test_leaving_tolerance_clears_previous_evidence(runtime):
    update(runtime, 10.0)
    rejected = update(
        runtime,
        10.5,
        monitoring=status(10.5, latitude=38.001),
    )
    assert rejected.sample_count == 0
    assert not rejected.sequence_met

    result = update(runtime, 11.0)
    assert result.sample_count == 1


@pytest.mark.parametrize(
    "kind",
    ["stale", "wrong_source", "cancelled", "recovery", "wrong_clock"],
)
def test_unavailable_context_clears_evidence(runtime, kind):
    update(runtime, 10.0)
    monitoring = status(10.5)
    changes = {}

    if kind == "stale":
        monitoring = status(10.5, receipt=9.0)
    elif kind == "wrong_source":
        monitoring = status(10.5, system_id=2)
    elif kind == "cancelled":
        monitoring = replace(monitoring, cancellation_requested=True)
    elif kind == "recovery":
        changes["recovery_in_progress"] = True
    else:
        changes["declared_clock"] = ClockDomain("local", "other-session")

    result = update(runtime, 10.5, monitoring=monitoring, **changes)

    assert result.sample_count == 0
    assert not result.sequence_met


def test_route_mutation_invalidates_evidence(runtime):
    update(runtime, 10.0)
    _, route, _ = runtime
    route.get_waypoints()[0].latitude = 38.001

    result = update(runtime, 10.5)

    assert result.sample_count == 0
    assert not result.sequence_met


def test_older_receipt_is_rejected(runtime):
    update(runtime, 10.0)
    update(runtime, 10.5)

    result = update(
        runtime,
        10.6,
        monitoring=status(10.6, receipt=10.4),
    )

    assert result.reason == "OUT_OF_ORDER_RECEIPT"
    assert result.sample_count == 0


def test_deadline_closes_session(runtime):
    update(runtime, 10.0)

    result = update(runtime, 30.0)
    assert result.reason == "TIMED_OUT"
    assert result.sample_count == 0

    later = update(runtime, 30.5)
    assert later.reason == "SESSION_CLOSED"
    assert not later.sequence_met


def test_clock_regression_closes_session(runtime):
    update(runtime, 10.5)

    result = update(runtime, 10.0)
    assert result.reason == "CLOCK_MOVED_BACKWARD"

    later = update(runtime, 11.0)
    assert later.reason == "SESSION_CLOSED"
    assert not later.sequence_met


def test_mission_state_change_requires_a_new_session(runtime):
    update(runtime, 10.0)

    result = update(
        runtime,
        10.5,
        mission_state=MissionState.RUNNING,
    )

    assert result.reason == "MISSION_CONTEXT_CHANGED"
    assert result.sample_count == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"dwell_s": 0},
        {"dwell_s": True},
        {"dwell_s": float("nan")},
        {"minimum_samples": 1},
        {"minimum_samples": True},
        {"minimum_samples": 2.5},
        {"maximum_gap_s": 0},
        {"maximum_gap_s": float("inf")},
    ],
)
def test_invalid_policy_is_rejected(changes):
    values = {
        "dwell_s": 3.0,
        "minimum_samples": 7,
        "maximum_gap_s": 1.0,
    }
    values.update(changes)

    with pytest.raises(ValueError):
        ProximitySequencePolicy(**values)

@pytest.fixture
def source_runtime(runtime):
    requirements, route, _ = runtime
    sequence = ProximitySequence(
        requirements=requirements,
        policy=ProximitySequencePolicy(
            dwell_s=3.0,
            minimum_samples=7,
            maximum_gap_s=1.0,
        ),
        route=capture_route(route),
        waypoint_index=0,
        deadline=30.0,
        require_source_time_progress=True,
    )
    return requirements, route, sequence


def source_status(now, source_time):
    monitoring = status(now)
    report = monitoring.last_report
    assert report is not None
    observation = report.observation
    assert observation is not None
    position = observation.position
    assert position is not None

    return replace(
        monitoring,
        last_report=replace(
            report,
            observation=replace(
                observation,
                position=replace(position, time_boot_ms=source_time),
            ),
        ),
    )


def test_increasing_source_times_allow_passive_sequence(source_runtime):
    for index in range(7):
        now = 10.0 + index * 0.5
        result = update(
            source_runtime,
            now,
            monitoring=source_status(now, 1000 + index * 500),
        )
        assert result.sequence_met is (index == 6)

    assert result.sample_count == 7
    assert not result.source_age_verified
    assert not result.arrival_confirmed
    assert not result.execution_enabled


def test_missing_source_time_resets_sequence(source_runtime):
    update(
        source_runtime,
        10.0,
        monitoring=source_status(10.0, 1000),
    )
    result = update(source_runtime, 10.5)

    assert result.reason == "SOURCE_TIME_UNAVAILABLE"
    assert result.sample_count == 0
    assert not result.sequence_met


def test_same_source_time_with_new_receipt_is_not_counted(source_runtime):
    update(
        source_runtime,
        10.0,
        monitoring=source_status(10.0, 1000),
    )
    result = update(
        source_runtime,
        10.5,
        monitoring=source_status(10.5, 1000),
    )

    assert result.reason == "SOURCE_TIME_NOT_ADVANCING"
    assert result.sample_count == 0
    assert not result.sequence_met

    restarted = update(
        source_runtime,
        11.0,
        monitoring=source_status(11.0, 1500),
    )
    assert restarted.sample_count == 1
    assert restarted.receipt_span_s == 0.0


@pytest.mark.parametrize(
    ("first", "second"),
    [(2000, 1500), (2**32 - 1, 0)],
)
def test_source_regression_closes_without_inferring_cause(
    source_runtime, first, second
):
    update(
        source_runtime,
        10.0,
        monitoring=source_status(10.0, first),
    )
    result = update(
        source_runtime,
        10.5,
        monitoring=source_status(10.5, second),
    )

    assert result.reason == "SOURCE_TIME_REGRESSED"
    assert result.sample_count == 0

    later = update(
        source_runtime,
        11.0,
        monitoring=source_status(11.0, first),
    )
    assert later.reason == "SESSION_CLOSED"
    assert not later.sequence_met


def test_source_history_survives_evidence_reset(source_runtime):
    update(
        source_runtime,
        10.0,
        monitoring=source_status(10.0, 1000),
    )
    update(source_runtime, 10.5)

    result = update(
        source_runtime,
        11.0,
        monitoring=source_status(11.0, 1000),
    )

    assert result.reason == "SOURCE_TIME_NOT_ADVANCING"
    assert result.sample_count == 0


@pytest.mark.parametrize("value", [None, 0, 1, "true"])
def test_source_progress_option_requires_boolean(runtime, value):
    requirements, route, _ = runtime

    with pytest.raises(TypeError, match="must be boolean"):
        ProximitySequence(
            requirements=requirements,
            policy=ProximitySequencePolicy(3.0, 7, 1.0),
            route=capture_route(route),
            waypoint_index=0,
            deadline=30.0,
            require_source_time_progress=value,
        )