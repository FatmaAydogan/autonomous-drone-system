"""Remaining passive navigation boundaries; no transport or mission execution."""

import math
from typing import Any, cast
from unittest.mock import patch

import pytest

from navigation.arrival import (
    has_reached_waypoint,
    has_reached_waypoint_with_fresh_position,
)
from navigation.coordinate_validation import validate_coordinates
from navigation.distance import EARTH_RADIUS_M, horizontal_distance_m
from navigation.position import Position
from navigation.route import Route
from navigation.waypoint import Waypoint, validated_waypoint_values
from telemetry.flight_observation import PositionSnapshot

INVALID_TARGETS = [
    ("latitude", 90.00001, ValueError),
    ("latitude", -90.00001, ValueError),
    ("longitude", 180.00001, ValueError),
    ("longitude", -180.00001, ValueError),
    ("latitude", float("nan"), ValueError),
    ("longitude", float("inf"), ValueError),
    ("relative_altitude_m", 0, ValueError),
    ("relative_altitude_m", -5, ValueError),
    ("relative_altitude_m", 10**400, ValueError),
    ("relative_altitude_m", -(10**400), ValueError),
    ("relative_altitude_m", float("nan"), ValueError),
    ("relative_altitude_m", float("inf"), ValueError),
    ("relative_altitude_m", True, TypeError),
    ("relative_altitude_m", "10", TypeError),
    ("relative_altitude_m", None, TypeError),
    ("latitude", True, TypeError),
    ("longitude", False, TypeError),
    ("longitude", None, TypeError),
]


@pytest.mark.parametrize("field,value,error", INVALID_TARGETS)
def test_mutated_target_is_rejected_at_every_consumption(
    field: str, value: object, error: type[Exception]
) -> None:
    route = Route()
    target = Waypoint(38, 29, 10)
    route.add_waypoint(target)
    saved = route.get_waypoints()
    setattr(target, field, value)

    with pytest.raises(error):
        route.add_waypoint(target)
    with pytest.raises(error):
        route.get_waypoints()
    # A previously returned tuple must not let a corrupted target report arrival.
    with pytest.raises(error):
        has_reached_waypoint(38, 29, -5, saved[0], 1, 1)
    with patch("navigation.position.time.monotonic", return_value=100):
        position = Position(38, 29, 10)
    with (
        patch("navigation.position.time.monotonic", return_value=200),
        pytest.raises(error),
    ):
        has_reached_waypoint_with_fresh_position(position, saved[0], 1, 1, 2)

    # Restore a valid value and verify rejected insertion did not grow the route.
    setattr(
        target,
        field,
        {"latitude": 38, "longitude": 29, "relative_altitude_m": 10}[field],
    )
    assert route.get_waypoints() == (target,)


@pytest.mark.parametrize("field", ["latitude", "longitude", "relative_altitude_m"])
def test_missing_mutated_target_field_is_a_value_error(field: str) -> None:
    target = Waypoint(38, 29, 10)
    route = Route()
    route.add_waypoint(target)
    delattr(target, field)
    with pytest.raises(ValueError, match="fields are missing"):
        validated_waypoint_values(target)
    with pytest.raises(ValueError):
        route.get_waypoints()
    with pytest.raises(ValueError):
        has_reached_waypoint(38, 29, 10, target, 1, 1)


def test_empty_duplicate_routes_identity_and_valid_mutation_are_preserved() -> None:
    route = Route()
    assert route.get_waypoints() == ()
    first, second = Waypoint(38, 29, 10), Waypoint(39, 30, 20)
    route.add_waypoint(first)
    route.add_waypoint(second)
    saved = route.get_waypoints()
    route.add_waypoint(first)
    assert saved == (first, second)
    assert route.get_waypoints() == (first, second, first)
    assert route.get_waypoints()[0] is first
    first.relative_altitude_m = 15
    assert validated_waypoint_values(first) == (38, 29, 15)
    assert has_reached_waypoint(38, 29, 15, saved[0], 1, 1)


@pytest.mark.parametrize("value", [None, "waypoint", True, 1, Position(38, 29, 10)])
def test_wrong_target_type_preserves_type_error(value: Any) -> None:
    with pytest.raises(TypeError):
        validated_waypoint_values(value)
    route = Route()
    with pytest.raises(TypeError):
        route.add_waypoint(value)
    assert route.get_waypoints() == ()


def test_arrival_uses_the_validated_captured_values() -> None:
    target = Waypoint(38, 29, 10)

    def distance(*args: object) -> float:
        # Simulate a later mutation after target consumption. This is not a
        # concurrency guarantee; the calculation must use its captured values.
        target.relative_altitude_m = -5
        return 0

    with patch("navigation.arrival.horizontal_distance_m", side_effect=distance):
        assert has_reached_waypoint(38, 29, -5, target, 1, 1) is False
    with pytest.raises(ValueError):
        has_reached_waypoint(38, 29, -5, target, 1, 1)


@pytest.mark.parametrize(
    "lat,lon",
    [
        (math.nextafter(90, math.inf), 0),
        (math.nextafter(-90, -math.inf), 0),
        (0, math.nextafter(180, math.inf)),
        (0, math.nextafter(-180, -math.inf)),
    ],
)
def test_immediately_outside_coordinate_limits(lat: float, lon: float) -> None:
    with pytest.raises(ValueError):
        validate_coordinates(lat, lon)


@pytest.mark.parametrize("lat", [-90, 90])
@pytest.mark.parametrize("lon", [-180, 180])
def test_all_exact_coordinate_corners(lat: int, lon: int) -> None:
    validate_coordinates(lat, lon)
    assert Waypoint(lat, lon, 1).latitude == lat


@pytest.mark.parametrize(
    "a,b,expected",
    [
        ((90, 0), (90, 180), 0),
        ((-90, 0), (-90, -180), 0),
        ((90, 0), (-90, 0), math.pi * EARTH_RADIUS_M),
        ((0, 0), (0, 180), math.pi * EARTH_RADIUS_M),
        ((38, 29), (-38, -151), math.pi * EARTH_RADIUS_M),
    ],
)
def test_polar_and_antipodal_distance(
    a: tuple[float, float], b: tuple[float, float], expected: float
) -> None:
    # Haversine loses precision near antipodes through sqrt(1 - h).
    # This floating-point test budget is not operational position accuracy.
    budget = 1e-6 if expected == 0 else 4 * EARTH_RADIUS_M * math.sqrt(math.ulp(1.0))
    assert horizontal_distance_m(*a, *b) == pytest.approx(expected, rel=0, abs=budget)


@pytest.mark.parametrize(
    "a,b",
    [
        ((0, 0), (0, 0)),
        ((38, 29), (40, 30)),
        ((0, 179.9), (0, -179.9)),
        ((89.999, 120), (-89.999, -60)),
        ((-90, 0), (90, 180)),
    ],
)
def test_distance_symmetry_and_nonnegative_finite_output(
    a: tuple[float, float], b: tuple[float, float]
) -> None:
    forward, reverse = horizontal_distance_m(*a, *b), horizontal_distance_m(*b, *a)
    assert math.isfinite(forward) and forward >= 0
    assert forward == pytest.approx(reverse, rel=1e-12, abs=1e-6)


def test_immediately_outside_horizontal_tolerance() -> None:
    # Exact inclusion is Tuğçe's unchanged test from commit 2491f605b0fa667f.
    with patch(
        "navigation.arrival.horizontal_distance_m",
        return_value=math.nextafter(2, math.inf),
    ):
        assert has_reached_waypoint(38, 29, 10, Waypoint(38, 29, 10), 2, 1) is False


@pytest.mark.parametrize(
    "altitude,expected",
    [
        (9.0, True),
        (11.0, True),
        (math.nextafter(9, -math.inf), False),
        (math.nextafter(11, math.inf), False),
    ],
)
def test_immediate_vertical_tolerance_boundaries(
    altitude: float, expected: bool
) -> None:
    assert (
        has_reached_waypoint(38, 29, altitude, Waypoint(38, 29, 10), 1, 1) is expected
    )


@pytest.mark.parametrize("altitude", [-(2**31) - 1, 2**31])
def test_snapshot_relative_altitude_first_outside_wire_range(altitude: int) -> None:
    with pytest.raises(ValueError):
        PositionSnapshot(38, 29, altitude / 1000, 1, 1, 10)


@pytest.mark.parametrize(
    "invalid",
    [10**400, -(10**400), float("nan"), float("inf"), True, False, None, "100", [], {}],
)
def test_corrupt_legacy_receipt_time_is_never_fresh(invalid: object) -> None:
    position = Position(38, 29, 10)
    # Deliberately violate the mutable legacy object's typed field contract.
    cast(Any, position).received_at = invalid
    with patch("navigation.position.time.monotonic", return_value=100):
        assert position.is_fresh(2) is False


def test_missing_legacy_receipt_time_is_not_fresh() -> None:
    position = Position(38, 29, 10)
    del position.received_at
    assert position.is_fresh(2) is False


@pytest.mark.parametrize(
    "invalid", [10**400, -(10**400), float("nan"), float("inf"), True]
)
def test_invalid_clock_cannot_make_legacy_position_fresh(invalid: object) -> None:
    position = Position(38, 29, 10)
    with patch("navigation.position.time.monotonic", return_value=invalid):
        assert position.is_fresh(2) is False
