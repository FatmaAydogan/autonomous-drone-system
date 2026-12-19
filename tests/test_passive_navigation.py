"""Deterministic passive integration; all transports and clocks are fake."""

from collections.abc import Iterator
from dataclasses import FrozenInstanceError, replace
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import MagicMock, patch

import pytest
from pymavlink import mavutil

from autonomy.drone_controller import DroneController
from autonomy.flight_supervisor import FlightSupervisor, SafetyEvent, SafetyReport
from autonomy.mission_coordinator import MissionCoordinator
from autonomy.mission_manager import MissionManager, MissionState
from navigation.observation_adapter import (
    has_reached_waypoint_from_report,
    position_from_report,
)
from navigation.waypoint import Waypoint
from telemetry.flight_observation import FlightObservation, PositionSnapshot
from telemetry.ownership import TelemetryBusyError


class Clock:
    now = 10.0

    def __call__(self) -> float:
        return self.now


def message(kind: str, **fields: object) -> SimpleNamespace:
    return SimpleNamespace(
        get_type=lambda: kind,
        get_srcSystem=lambda: 1,
        get_srcComponent=lambda: 1,
        **fields,
    )


def heartbeat() -> SimpleNamespace:
    return message(
        "HEARTBEAT",
        base_mode=129,
        custom_mode=4,
        autopilot=mavutil.mavlink.MAV_AUTOPILOT_ARDUPILOTMEGA,
        type=mavutil.mavlink.MAV_TYPE_QUADROTOR,
    )


def position(**changes: object) -> SimpleNamespace:
    fields: dict[str, object] = {
        "lat": 380_000_000,
        "lon": 290_000_000,
        "relative_alt": 10_000,
        "alt": 999_000,
        "time_boot_ms": 0,
    }
    fields.update(changes)
    return message("GLOBAL_POSITION_INT", **fields)


Setup = tuple[DroneController, MagicMock, Clock, list[object], FlightSupervisor]


@pytest.fixture
def setup() -> Iterator[Setup]:
    drone = DroneController()
    connection = MagicMock()
    connection.target_system = connection.target_component = 1
    drone.connection = connection
    clock = Clock()
    messages: list[object] = [heartbeat(), position()]

    def receive(**kwargs: object) -> object:
        clock.now += min(0.1 if messages else 1.0, cast(float, kwargs["timeout"]))
        return messages.pop(0) if messages else None

    connection.recv_match.side_effect = receive
    with patch("autonomy.drone_controller.time.monotonic", side_effect=clock):
        yield drone, connection, clock, messages, FlightSupervisor(drone, clock=clock)


def convert(report: SafetyReport, now: float = 11.0):
    return position_from_report(
        report,
        2.0,
        expected_system=1,
        expected_component=1,
        now=now,
    )


def test_valid_position_preserves_identity_time_and_relative_altitude(
    setup: Setup,
) -> None:
    _, connection, clock, _, supervisor = setup
    report = supervisor.observe()
    value = convert(report, clock.now)
    assert (value.latitude, value.longitude, value.relative_altitude_m) == (38, 29, 10)
    assert report.observation is not None
    snapshot = report.observation.position
    assert snapshot is not None
    assert (snapshot.system_id, snapshot.component_id) == (1, 1)
    assert snapshot.message_type == "GLOBAL_POSITION_INT"
    assert (
        value.received_at
        == snapshot.received_at
        == report.observation.position_received_at
    )
    assert snapshot.source_age_verified is False
    assert report.observation.source_age_verified is False
    assert connection.mav.mock_calls == []
    # Conversion and arrival consume only existing data: never another read.
    calls = connection.recv_match.call_count
    assert (
        has_reached_waypoint_from_report(
            report,
            Waypoint(38, 29, 10),
            1,
            1,
            2,
            expected_system=1,
            expected_component=1,
            now=clock.now,
        )
        is True
    )
    assert connection.recv_match.call_count == calls
    assert connection.mav.mock_calls == []


@pytest.mark.parametrize("field", ["lat", "lon", "relative_alt"])
@pytest.mark.parametrize(
    "bad",
    [
        None,
        True,
        False,
        float("nan"),
        float("inf"),
        float("-inf"),
        "1",
        1.0,
        [],
        2**32,
        -(2**32),
    ],
)
def test_invalid_raw_fields_never_become_navigation(
    setup: Setup, field: str, bad: object
) -> None:
    _, connection, _, messages, supervisor = setup
    # A malformed later sample must also invalidate an earlier valid sample.
    messages.append(position(**{field: bad}))
    report = supervisor.observe()
    assert SafetyEvent.INVALID_TELEMETRY in report.events
    assert report.observation is not None and report.observation.position is None
    with pytest.raises(ValueError):
        convert(report)
    assert connection.mav.mock_calls == []


@pytest.mark.parametrize("field", ["lat", "lon", "relative_alt"])
def test_missing_raw_field_is_invalid(setup: Setup, field: str) -> None:
    _, _, _, messages, supervisor = setup
    invalid = position()
    delattr(invalid, field)
    messages[:] = [heartbeat(), invalid]
    report = supervisor.observe()
    assert SafetyEvent.INVALID_TELEMETRY in report.events
    with pytest.raises(ValueError):
        convert(report)


@pytest.mark.parametrize(
    "lat,lon", [(-900_000_000, -1_800_000_000), (900_000_000, 1_800_000_000), (0, 0)]
)
def test_coordinate_boundaries(setup: Setup, lat: int, lon: int) -> None:
    _, _, clock, messages, supervisor = setup
    messages[:] = [heartbeat(), position(lat=lat, lon=lon)]
    value = convert(supervisor.observe(), clock.now)
    assert value.latitude == lat / 1e7 and value.longitude == lon / 1e7


@pytest.mark.parametrize(
    "fields",
    [
        {"lat": 900_000_001},
        {"lat": -900_000_001},
        {"lon": 1_800_000_001},
        {"lon": -1_800_000_001},
    ],
)
def test_geographic_range_rejected_before_scaling(
    setup: Setup, fields: dict[str, int]
) -> None:
    _, _, _, messages, supervisor = setup
    messages[:] = [heartbeat(), position(**fields)]
    with pytest.raises(ValueError):
        convert(supervisor.observe())


@pytest.mark.parametrize("source", ["get_srcSystem", "get_srcComponent"])
@pytest.mark.parametrize("bad", [0, -1, 256, True, None, "1", 1.0, float("nan"), 2])
def test_invalid_or_foreign_sources_cannot_supply_position(
    setup: Setup, source: str, bad: object
) -> None:
    _, _, _, messages, supervisor = setup
    invalid = position()
    setattr(invalid, source, lambda: bad)
    messages[:] = [heartbeat(), invalid]
    report = supervisor.observe()
    assert report.observation is not None and report.observation.position is None
    with pytest.raises(ValueError):
        convert(report)


@pytest.mark.parametrize("missing", ["heartbeat", "position", "both"])
def test_incomplete_window_is_unavailable(setup: Setup, missing: str) -> None:
    _, _, _, messages, supervisor = setup
    messages[:] = {"heartbeat": [position()], "position": [heartbeat()], "both": []}[
        missing
    ]
    with pytest.raises(ValueError):
        convert(supervisor.observe())


@pytest.mark.parametrize("now", [9.0, 12.21, float("nan"), float("inf"), True])
def test_expired_future_or_invalid_time_is_rejected(setup: Setup, now: float) -> None:
    report = setup[-1].observe()
    with pytest.raises(ValueError):
        convert(report, now)


def test_exact_age_boundary_and_timestamp_not_refreshed(setup: Setup) -> None:
    report = setup[-1].observe()
    assert report.observation is not None and report.observation.position is not None
    receipt = report.observation.position.received_at
    # Heartbeat is earlier and therefore expires first.
    hb = report.observation.heartbeat_received_at
    assert hb is not None
    assert convert(report, hb + 2).received_at == receipt
    with pytest.raises(ValueError):
        convert(report, hb + 2.001)


def test_late_message_is_discarded(setup: Setup) -> None:
    _, connection, clock, _, supervisor = setup

    def late(**kwargs: object) -> object:
        clock.now += 2
        return position()

    connection.recv_match.side_effect = late
    report = supervisor.observe(timeout=1)
    assert report.observation is not None and report.observation.position is None
    with pytest.raises(ValueError):
        convert(report, clock.now)


@pytest.mark.parametrize("error", [ConnectionError("lost"), OSError("closed")])
def test_connection_loss_is_not_healthy(setup: Setup, error: Exception) -> None:
    drone, connection, _, _, supervisor = setup
    connection.recv_match.side_effect = error
    report = supervisor.observe()
    assert report.events == (SafetyEvent.CONNECTION_LOST,)
    with pytest.raises(ValueError):
        convert(report)
    with drone.telemetry_access.claim("controller"):
        pass
    assert connection.mav.mock_calls == []


def test_ownership_contention_performs_no_read(setup: Setup) -> None:
    drone, connection, _, _, supervisor = setup
    with drone.telemetry_access.claim("controller"):
        report = supervisor.observe()
        with pytest.raises(TelemetryBusyError):
            drone.observe_flight()
    assert report.events == (SafetyEvent.OBSERVATION_BUSY,)
    connection.recv_match.assert_not_called()
    assert connection.mav.mock_calls == []
    with pytest.raises(ValueError):
        convert(report)


def test_immutable_snapshot_and_independent_legacy_position(setup: Setup) -> None:
    report = setup[-1].observe()
    assert report.observation is not None and report.observation.position is not None
    with pytest.raises(FrozenInstanceError):
        cast(Any, report.observation.position).latitude = 0
    with pytest.raises(FrozenInstanceError):
        cast(Any, report.observation).position = None
    value = convert(report)
    value.latitude = 0
    value.received_at = 0
    assert convert(report).latitude == 38
    assert convert(report).received_at != 0


@pytest.mark.parametrize(
    "field,value",
    [
        ("latitude", True),
        ("longitude", 181),
        ("relative_altitude_m", float("nan")),
        ("system_id", True),
        ("component_id", 256),
        ("received_at", float("inf")),
    ],
)
def test_snapshot_rejects_invalid_construction(field: str, value: object) -> None:
    fields: dict[str, Any] = {
        "latitude": 38,
        "longitude": 29,
        "relative_altitude_m": 10,
        "system_id": 1,
        "component_id": 1,
        "received_at": 10,
    }
    fields[field] = value
    with pytest.raises(ValueError):
        PositionSnapshot(**fields)


@pytest.mark.parametrize(
    "field,value",
    [
        ("position_received_at", 9.0),
        ("relative_altitude", 3),
        ("position", None),
        ("heartbeat_received_at", None),
    ],
)
def test_inconsistent_or_incomplete_snapshot_is_rejected(
    setup: Setup, field: str, value: object
) -> None:
    report = setup[-1].observe()
    assert report.observation is not None
    modified = replace(
        report, observation=replace(cast(Any, report.observation), **{field: value})
    )
    with pytest.raises(ValueError):
        convert(modified)


def test_shutdown_report_cannot_supply_navigation(setup: Setup) -> None:
    supervisor = setup[-1]
    supervisor.observe()
    report = supervisor.close()
    with pytest.raises(ValueError):
        convert(report)
    with pytest.raises(ValueError):
        convert(supervisor.observe())


def test_navigation_never_transitions_mission_and_cancellation_is_not_arrival(
    setup: Setup,
) -> None:
    _, connection, _, _, supervisor = setup
    manager = MissionManager()
    manager.prepare()
    controller = MagicMock()
    coordinator = MissionCoordinator(manager, controller, supervisor)
    report = supervisor.observe()
    convert(report)
    assert manager.state is MissionState.READY
    coordinator.cancel_mission()
    assert manager.state is MissionState.CANCELLED
    convert(report)  # A cached mathematical position grants no authority to resume.
    assert manager.state is MissionState.CANCELLED
    coordinator.shutdown()
    with pytest.raises(ValueError):
        convert(supervisor.observe())
    assert controller.mock_calls == []
    assert connection.mav.mock_calls == []


def test_legacy_altitude_only_snapshot_is_not_navigation_data() -> None:
    legacy = FlightObservation(10, "GUIDED", True, 10, 10)
    report = SafetyReport(10, legacy, (SafetyEvent.RECEIPT_HEALTHY,), False)
    with pytest.raises(ValueError):
        convert(report, 10)


@pytest.mark.parametrize("bad", [0, -1, True, None, "2", float("nan"), float("inf")])
def test_adapter_rejects_invalid_age_limit(setup: Setup, bad: object) -> None:
    report = setup[-1].observe()
    with pytest.raises(ValueError):
        position_from_report(
            report, cast(float, bad), expected_system=1, expected_component=1, now=11
        )


@pytest.mark.parametrize("system,component", [(2, 1), (1, 2), (True, 1), (1, 0)])
def test_adapter_rechecks_expected_identity(
    setup: Setup, system: int, component: int
) -> None:
    report = setup[-1].observe()
    with pytest.raises(ValueError):
        position_from_report(
            report, 2, expected_system=system, expected_component=component, now=11
        )


@pytest.mark.parametrize("altitude", [-(2**31), 0, 2**31 - 1])
def test_relative_altitude_wire_limits(setup: Setup, altitude: int) -> None:
    _, _, _, messages, supervisor = setup
    messages[:] = [heartbeat(), position(relative_alt=altitude)]
    assert convert(supervisor.observe()).relative_altitude_m == altitude / 1000


def test_report_timestamp_cannot_predate_telemetry(setup: Setup) -> None:
    report = setup[-1].observe()
    with pytest.raises(ValueError):
        convert(replace(report, observed_at=10))


def test_report_intervention_cannot_be_ignored(setup: Setup) -> None:
    report = setup[-1].observe()
    with pytest.raises(ValueError):
        convert(replace(report, operator_intervention_required=True))


def test_invalid_source_accessor_invalidates_whole_window(setup: Setup) -> None:
    _, _, _, messages, supervisor = setup
    bad = position()
    del bad.get_srcSystem
    messages.append(bad)
    report = supervisor.observe()
    assert SafetyEvent.INVALID_TELEMETRY in report.events
    with pytest.raises(ValueError):
        convert(report)


def test_shutdown_during_read_rejects_late_healthy_payload(setup: Setup) -> None:
    _, connection, clock, _, supervisor = setup

    def shutdown(**kwargs: object) -> object:
        clock.now += 0.5
        supervisor.close()
        return position()

    connection.recv_match.side_effect = shutdown
    report = supervisor.observe()
    assert report.events == (SafetyEvent.OBSERVATION_STOPPED,)
    with pytest.raises(ValueError):
        convert(report)
    assert connection.mav.mock_calls == []


def test_interruption_is_reported_and_ownership_released(setup: Setup) -> None:
    drone, connection, _, _, supervisor = setup
    connection.recv_match.side_effect = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        supervisor.observe()
    assert supervisor.last_report is not None
    with pytest.raises(ValueError):
        convert(supervisor.last_report)
    with drone.telemetry_access.claim("controller"):
        pass
    assert connection.mav.mock_calls == []


def test_failed_arrival_does_not_issue_commands(setup: Setup) -> None:
    _, connection, clock, _, supervisor = setup
    report = supervisor.observe()
    assert (
        has_reached_waypoint_from_report(
            report,
            Waypoint(39, 29, 10),
            1,
            1,
            2,
            expected_system=1,
            expected_component=1,
            now=clock.now,
        )
        is False
    )
    assert connection.mav.mock_calls == []


@pytest.mark.parametrize("altitude", [-(2**31) - 1, 2**31])
def test_raw_altitude_first_outside_signed_wire_range(
    setup: Setup, altitude: int
) -> None:
    _, connection, _, messages, supervisor = setup
    messages[:] = [heartbeat(), position(relative_alt=altitude)]
    report = supervisor.observe()
    assert SafetyEvent.INVALID_TELEMETRY in report.events
    assert report.observation is not None and report.observation.position is None
    with pytest.raises(ValueError):
        convert(report)
    assert connection.mav.mock_calls == []
