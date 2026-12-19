"""Main/feature reconciliation regressions; no live transports or flight commands."""

import ast
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from navigation.arrival_monitor import wait_until_waypoint_reached
from navigation.route import Route
from navigation.waypoint import Waypoint
from telemetry.position_decoder import decode_position
from telemetry.position_reader import read_position


def message(**changes: object) -> SimpleNamespace:
    fields: dict[str, object] = {
        "lat": 380_000_000,
        "lon": 290_000_000,
        "relative_alt": 10_000,
    }
    fields.update(changes)
    return SimpleNamespace(
        get_type=lambda: "GLOBAL_POSITION_INT",
        get_srcSystem=lambda: 1,
        get_srcComponent=lambda: 1,
        **fields,
    )


@pytest.mark.parametrize("field", ["lat", "lon", "relative_alt"])
@pytest.mark.parametrize("bad", [10**1000, -(10**1000)])
def test_decoder_rejects_overflow_before_scaling(field: str, bad: int) -> None:
    with pytest.raises(ValueError):
        decode_position(message(**{field: bad}), 1, 1)


@pytest.mark.parametrize("field", ["lat", "lon", "relative_alt"])
@pytest.mark.parametrize(
    "bad", [True, False, None, "1", 1.0, float("nan"), float("inf")]
)
def test_decoder_preserves_type_error_for_non_integer_wire_values(
    field: str, bad: object
) -> None:
    with pytest.raises(TypeError):
        decode_position(message(**{field: bad}), 1, 1)


@pytest.mark.parametrize("field", ["lat", "lon", "relative_alt"])
def test_decoder_missing_field_is_explicit_value_error(field: str) -> None:
    value = message()
    delattr(value, field)
    with pytest.raises(ValueError, match="Missing position field"):
        decode_position(value, 1, 1)


@pytest.mark.parametrize(
    "field,low,high",
    [
        ("lat", -900_000_000, 900_000_000),
        ("lon", -1_800_000_000, 1_800_000_000),
        ("relative_alt", -(2**31), 2**31 - 1),
    ],
)
def test_decoder_exact_wire_limits_and_first_invalid(
    field: str, low: int, high: int
) -> None:
    for value in (low, high):
        assert decode_position(message(**{field: value}), 1, 1) is not None
    for value in (low - 1, high + 1):
        with pytest.raises(ValueError):
            decode_position(message(**{field: value}), 1, 1)


@pytest.mark.parametrize("bad", [10**1000, -(10**1000)])
@pytest.mark.parametrize(
    "field", ["horizontal_tolerance_m", "altitude_tolerance_m", "max_age_s", "timeout"]
)
def test_monitor_overflow_is_value_error_before_read(field: str, bad: int) -> None:
    arguments = {
        "horizontal_tolerance_m": 1,
        "altitude_tolerance_m": 1,
        "max_age_s": 1,
        "timeout": 5,
    }
    arguments[field] = bad
    with (
        patch("navigation.arrival_monitor.read_position") as reader,
        pytest.raises(ValueError),
    ):
        wait_until_waypoint_reached(Mock(), Waypoint(38, 29, 10), **arguments)
    reader.assert_not_called()


@pytest.mark.parametrize("bad", [10**1000, -(10**1000)])
def test_reader_overflow_is_value_error_before_read(bad: int) -> None:
    connection = Mock()
    with pytest.raises(ValueError):
        read_position(connection, timeout=bad)
    connection.recv_match.assert_not_called()


@pytest.mark.parametrize("utility", ["reader", "monitor"])
@pytest.mark.parametrize(
    "clock_values",
    [
        [float("nan")],
        [float("inf")],
        [10**1000],
        [100.0, float("nan")],
        [100.0, 100.0, float("nan")],
    ],
)
def test_non_finite_clock_cannot_confirm_arrival_or_position(
    utility: str, clock_values: list[float]
) -> None:
    connection = Mock(target_system=1, target_component=1)
    connection.recv_match.return_value = message()
    target = Waypoint(38, 29, 10)
    module = (
        "telemetry.position_reader"
        if utility == "reader"
        else "navigation.arrival_monitor"
    )
    with (
        patch(f"{module}.time.monotonic", side_effect=clock_values),
        pytest.raises(ValueError),
    ):
        if utility == "reader":
            read_position(connection)
        else:
            wait_until_waypoint_reached(connection, target, 1, 1, 1)


@pytest.mark.parametrize("utility", ["reader", "monitor"])
def test_non_finite_deadline_rejected_before_transport(utility: str) -> None:
    connection = Mock()
    module = (
        "telemetry.position_reader"
        if utility == "reader"
        else "navigation.arrival_monitor"
    )
    with (
        patch(f"{module}.time.monotonic", return_value=1e308),
        pytest.raises(ValueError),
    ):
        if utility == "reader":
            read_position(connection, timeout=1e308)
        else:
            wait_until_waypoint_reached(
                connection, Waypoint(38, 29, 10), 1, 1, 1, timeout=1e308
            )
    connection.recv_match.assert_not_called()


def test_mutated_waypoint_rejected_before_blocking_reader() -> None:
    target = Waypoint(38, 29, 10)
    target.relative_altitude_m = -1
    with (
        patch("navigation.arrival_monitor.read_position") as reader,
        pytest.raises(ValueError),
    ):
        wait_until_waypoint_reached(Mock(), target, 1, 1, 1)
    reader.assert_not_called()


def test_main_reader_monitor_route_share_domain_and_emit_no_commands() -> None:
    connection = Mock(target_system=1, target_component=1)
    connection.recv_match.return_value = message()
    target = Waypoint(38, 29, 10)
    route = Route()
    route.add_waypoint(target)
    with patch("navigation.arrival_monitor.time.monotonic", return_value=100):
        assert wait_until_waypoint_reached(
            connection, route.get_waypoints()[0], 1, 1, 1
        )
    assert route.get_waypoints()[0] is target
    connection.recv_match.assert_called_once()
    assert connection.mav.mock_calls == []


def test_legacy_reader_and_monitor_unreachable_from_active_application_imports() -> (
    None
):
    root = Path(__file__).resolve().parents[1]
    paths = [root / "main.py"] + [
        p
        for d in ("autonomy", "telemetry", "navigation")
        for p in (root / d).glob("*.py")
    ]
    graph: dict[str, set[str]] = {}
    for path in paths:
        if not path.exists():
            continue
        name = ".".join(path.relative_to(root).with_suffix("").parts)
        edges: set[str] = set()
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                edges.update(item.name for item in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                edges.add(node.module)
        graph[name] = edges
    pending = [
        "main",
        "autonomy.mission_coordinator",
        "autonomy.flight_supervisor",
        "autonomy.drone_controller",
        "navigation.runtime_availability",
    ]
    seen: set[str] = set()
    while pending:
        name = pending.pop()
        if name not in seen:
            seen.add(name)
            pending.extend(graph.get(name, set()) - seen)
    assert not seen & {
        "navigation.arrival_monitor",
        "telemetry.position_reader",
        "telemetry.position_decoder",
    }
