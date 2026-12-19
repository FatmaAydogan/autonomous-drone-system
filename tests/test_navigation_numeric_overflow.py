"""Conversion overflow is a validation failure, never a navigation result."""

from collections.abc import Callable, Iterator
from dataclasses import replace
from decimal import Decimal
from typing import Any, cast
from unittest.mock import MagicMock, patch

import pytest

from autonomy.flight_supervisor import FlightSupervisor, SafetyEvent, SafetyReport
from autonomy.mission_coordinator import MissionCoordinator, MonitoringConfig
from autonomy.mission_manager import MissionManager, MissionState
from navigation.arrival import (
    has_reached_waypoint,
    has_reached_waypoint_with_fresh_position,
)
from navigation.observation_adapter import position_from_report
from navigation.position import Position
from navigation.runtime_availability import navigation_availability
from navigation.waypoint import Waypoint
from numeric_validation import is_finite_number
from telemetry.flight_observation import FlightObservation, PositionSnapshot

HUGE = 10**400
INVALID_NUMBERS: list[object] = [HUGE, -HUGE, float("nan"), float("inf"), float("-inf")]
UNSUPPORTED: list[object] = [True, False, None, "1", [], {}, complex(1), Decimal(1)]


@pytest.mark.parametrize("value", [0, -1, 1, 1.25, -1.25, 2**100, 1e308])
def test_helper_accepts_existing_finite_numbers(value: object) -> None:
    assert is_finite_number(value) is True


@pytest.mark.parametrize("value", INVALID_NUMBERS + UNSUPPORTED)
def test_helper_reports_invalid_scalars_without_raising(value: object) -> None:
    assert is_finite_number(value) is False


DOMAIN_CALLS: list[Callable[[Any], object]] = [
    lambda value: Waypoint(38, 29, value),
    lambda value: Position(38, 29, value),
    lambda value: Position(38, 29, 10).is_fresh(value),
    lambda value: has_reached_waypoint(38, 29, value, Waypoint(38, 29, 10), 1, 1),
    lambda value: has_reached_waypoint(38, 29, 10, Waypoint(38, 29, 10), value, 1),
    lambda value: has_reached_waypoint(38, 29, 10, Waypoint(38, 29, 10), 1, value),
    lambda value: has_reached_waypoint_with_fresh_position(
        Position(38, 29, 10),
        Waypoint(38, 29, 10),
        1,
        1,
        value,
    ),
]
DOMAIN_NAMES = [
    "waypoint-alt",
    "position-alt",
    "position-age",
    "arrival-alt",
    "horizontal-tolerance",
    "altitude-tolerance",
    "fresh-arrival-age",
]


@pytest.mark.parametrize("call", DOMAIN_CALLS, ids=DOMAIN_NAMES)
@pytest.mark.parametrize("value", INVALID_NUMBERS)
def test_domain_numeric_failures_are_value_errors(
    call: Callable[[Any], object],
    value: object,
) -> None:
    with pytest.raises(ValueError):
        call(value)


@pytest.mark.parametrize("call", DOMAIN_CALLS, ids=DOMAIN_NAMES)
@pytest.mark.parametrize("value", UNSUPPORTED)
def test_domain_preserves_type_errors(
    call: Callable[[Any], object],
    value: object,
) -> None:
    with pytest.raises(TypeError):
        call(value)


@pytest.mark.parametrize("value", [1, 1.25, 2**100, 1e308])
def test_valid_altitudes_are_not_coerced_or_rounded(value: float) -> None:
    assert Waypoint(38, 29, value).relative_altitude_m is value
    assert Position(38, 29, value).relative_altitude_m is value


@pytest.mark.parametrize("value", [0, -1, -1.25])
def test_measured_altitude_and_target_altitude_rules_remain_distinct(
    value: float,
) -> None:
    assert Position(38, 29, value).relative_altitude_m == value
    with pytest.raises(ValueError):
        Waypoint(38, 29, value)


@pytest.fixture
def report() -> SafetyReport:
    snapshot = PositionSnapshot(38, 29, 10, 1, 1, 10)
    observation = FlightObservation(10, "GUIDED", True, 10, 10, position=snapshot)
    return SafetyReport(10, observation, (SafetyEvent.RECEIPT_HEALTHY,), False)


@pytest.mark.parametrize("field", ["max_age_s", "now"])
@pytest.mark.parametrize("value", INVALID_NUMBERS + UNSUPPORTED)
def test_adapter_preserves_value_error_contract(
    report: SafetyReport,
    field: str,
    value: object,
) -> None:
    args: dict[str, Any] = {"max_age_s": 2, "now": 10}
    args[field] = value
    with pytest.raises(ValueError):
        position_from_report(report, expected_system=1, expected_component=1, **args)


@pytest.mark.parametrize(
    "field", ["observed_at", "heartbeat_received_at", "position_received_at"]
)
@pytest.mark.parametrize("value", [HUGE, -HUGE])
def test_report_receipt_timestamps_reject_conversion_overflow(
    report: SafetyReport,
    field: str,
    value: int,
) -> None:
    assert report.observation is not None
    malformed = (
        replace(report, observed_at=value)
        if field == "observed_at"
        else replace(
            report, observation=replace(cast(Any, report.observation), **{field: value})
        )
    )
    with pytest.raises(ValueError):
        position_from_report(
            malformed, 2, expected_system=1, expected_component=1, now=10
        )


@pytest.mark.parametrize(
    "field", ["latitude", "longitude", "relative_altitude_m", "received_at"]
)
@pytest.mark.parametrize("value", INVALID_NUMBERS + UNSUPPORTED)
def test_snapshot_keeps_value_error_contract(field: str, value: object) -> None:
    args: dict[str, Any] = {
        "latitude": 38,
        "longitude": 29,
        "relative_altitude_m": 10,
        "system_id": 1,
        "component_id": 1,
        "received_at": 10,
    }
    args[field] = value
    with pytest.raises(ValueError):
        PositionSnapshot(**args)


Runtime = tuple[MissionManager, MagicMock, MissionCoordinator]


@pytest.fixture
def runtime(report: SafetyReport) -> Iterator[Runtime]:
    manager = MissionManager()
    manager.prepare()
    source = MagicMock()
    source.observe_flight.return_value = report.observation
    supervisor = FlightSupervisor(source, clock=lambda: 10)
    coordinator = MissionCoordinator(manager, source, supervisor)
    with patch("autonomy.mission_coordinator.time.monotonic", return_value=10):
        coordinator.start_monitoring(MonitoringConfig(1, 0.25, 0.25, 2))
        coordinator.monitoring_tick()
        yield manager, source, coordinator


@pytest.mark.parametrize("value", INVALID_NUMBERS + UNSUPPORTED)
def test_runtime_invalid_instead_of_overflow(runtime: Runtime, value: object) -> None:
    manager, source, coordinator = runtime
    calls = list(source.mock_calls)
    status = coordinator.monitoring_status
    result = navigation_availability(
        coordinator,
        cast(float, value),
        expected_system=1,
        expected_component=1,
    )
    assert result.available is False
    assert result.reason == "INVALID" and result.position is None
    assert coordinator.monitoring_status == status
    assert source.mock_calls == calls
    assert manager.state is MissionState.READY
    assert all(c[0] == "observe_flight" for c in source.mock_calls)


@pytest.mark.parametrize("age", [1, 1.25, 2**100, 1e308])
def test_normal_runtime_and_arrival_are_unchanged(runtime: Runtime, age: float) -> None:
    manager, source, coordinator = runtime
    result = navigation_availability(
        coordinator,
        age,
        expected_system=1,
        expected_component=1,
    )
    assert result.available and result.position is not None
    assert result.position.received_at == 10
    assert (
        has_reached_waypoint_with_fresh_position(
            Position(38, 29, 10),
            Waypoint(38, 29, 10),
            1,
            1,
            age,
        )
        is True
    )
    assert manager.state is MissionState.READY
    assert [c[0] for c in source.mock_calls] == ["observe_flight"]


@pytest.mark.parametrize("value", [HUGE, -HUGE])
def test_runtime_return_clock_cannot_leak_overflow(
    report: SafetyReport, value: int
) -> None:
    # Isolate the return-boundary clock check without asking a scheduler to
    # operate on an intentionally impossible clock value.
    source = MagicMock()
    manager = MissionManager()
    manager.prepare()
    source.observe_flight.return_value = report.observation
    coordinator = MissionCoordinator(
        manager, source, FlightSupervisor(source, clock=lambda: 10)
    )
    with patch("autonomy.mission_coordinator.time.monotonic", return_value=10):
        coordinator.start_monitoring(MonitoringConfig(1, 0.25, 0.25, 2))
        coordinator.monitoring_tick()
        status = coordinator.monitoring_status
    provider = MagicMock()
    provider.monitoring_status = status
    with (
        patch(
            "navigation.runtime_availability.time.monotonic", side_effect=[10, value]
        ),
        patch(
            "navigation.runtime_availability.position_from_report", return_value=None
        ),
    ):
        result = navigation_availability(
            cast(MissionCoordinator, provider),
            2,
            expected_system=1,
            expected_component=1,
        )
    assert not result.available and result.position is None
    assert result.reason == "INVALID_CLOCK"
    assert manager.state is MissionState.READY
