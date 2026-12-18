"""Observation-only supervision using bounded fake transports and clocks."""

import logging
from collections.abc import Iterator
from dataclasses import FrozenInstanceError, replace
from types import SimpleNamespace
from typing import cast
from unittest.mock import MagicMock, patch

import pytest
from pymavlink import mavutil

from autonomy.drone_controller import DroneController
from autonomy.flight_supervisor import FlightSupervisor, SafetyEvent
from telemetry.flight_observation import FlightObservation


class FakeClock:
    def __init__(self, now: float = 0.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


def mav_message(
    kind: str, system: int = 1, component: int = 1, **fields: object
) -> SimpleNamespace:
    return SimpleNamespace(
        get_type=lambda: kind,
        get_srcSystem=lambda: system,
        get_srcComponent=lambda: component,
        **fields,
    )


def heartbeat(mode: int = 4, base_mode: int = 129) -> SimpleNamespace:
    return mav_message(
        "HEARTBEAT",
        base_mode=base_mode,
        custom_mode=mode,
        autopilot=mavutil.mavlink.MAV_AUTOPILOT_ARDUPILOTMEGA,
        type=mavutil.mavlink.MAV_TYPE_QUADROTOR,
    )


ObservationFixture = tuple[DroneController, MagicMock, FakeClock, list[object]]


@pytest.fixture
def observation_source() -> Iterator[ObservationFixture]:
    drone = DroneController()
    connection = MagicMock()
    connection.target_system = 1
    connection.target_component = 1
    drone.connection = connection
    clock = FakeClock()
    messages: list[object] = []

    def receive(**kwargs: object) -> object:
        clock.now += min(0.1 if messages else 1.0, cast(float, kwargs["timeout"]))
        return messages.pop(0) if messages else None

    connection.recv_match.side_effect = receive
    with patch("autonomy.drone_controller.time.monotonic", side_effect=clock):
        yield drone, connection, clock, messages


def test_healthy_receive_observation_sends_no_commands(
    observation_source: ObservationFixture,
) -> None:
    drone, connection, clock, messages = observation_source
    messages.extend(
        [
            heartbeat(),
            mav_message("GLOBAL_POSITION_INT", lat=0, lon=0, relative_alt=5_000),
            mav_message("EXTENDED_SYS_STATE", landed_state=2),
        ]
    )
    supervisor = FlightSupervisor(drone, clock=clock)
    report = supervisor.observe()
    assert report.events == (SafetyEvent.RECEIPT_HEALTHY,)
    assert report.operator_intervention_required is False
    assert report.observation is not None
    assert report.observation.armed is True
    assert report.observation.flight_mode == "GUIDED"
    assert report.observation.relative_altitude == 5.0
    assert report.observation.landed_state == 2
    assert report.observation.source_age_verified is False
    assert report.observation.heartbeat_received_at is not None
    assert report.observation.position_received_at is not None
    assert (
        0
        < report.observation.heartbeat_received_at
        < report.observation.position_received_at
    )
    connection.mav.assert_not_called()
    assert connection.mav.mock_calls == []


def test_missing_heartbeat_is_not_connection_health(
    observation_source: ObservationFixture,
) -> None:
    drone, _, clock, messages = observation_source
    messages.append(
        mav_message("GLOBAL_POSITION_INT", lat=0, lon=0, relative_alt=5_000)
    )
    report = FlightSupervisor(drone, clock=clock).observe()
    assert SafetyEvent.HEARTBEAT_MISSING in report.events
    assert SafetyEvent.ARM_STATE_UNKNOWN in report.events
    assert report.operator_intervention_required is True


def test_empty_window_does_not_reuse_previous_heartbeat(
    observation_source: ObservationFixture,
) -> None:
    drone, _, clock, messages = observation_source
    messages.extend(
        [
            heartbeat(),
            mav_message("GLOBAL_POSITION_INT", lat=0, lon=0, relative_alt=5_000),
        ]
    )
    supervisor = FlightSupervisor(drone, clock=clock)
    assert supervisor.observe().events == (SafetyEvent.RECEIPT_HEALTHY,)
    missing = supervisor.observe()
    assert SafetyEvent.HEARTBEAT_MISSING in missing.events
    assert missing.observation is not None
    assert missing.observation.armed is None


@pytest.mark.parametrize(
    "mode_id, mode_name", [(9, "LAND"), (6, "RTL"), (21, "SMART_RTL")]
)
def test_supervision_reports_and_preserves_safety_modes(
    observation_source: ObservationFixture, mode_id: int, mode_name: str
) -> None:
    drone, connection, clock, messages = observation_source
    messages.extend(
        [
            heartbeat(mode_id),
            mav_message("GLOBAL_POSITION_INT", lat=0, lon=0, relative_alt=5_000),
        ]
    )
    report = FlightSupervisor(drone, clock=clock).observe()
    assert SafetyEvent.UNEXPECTED_MODE in report.events
    assert report.observation is not None
    assert report.observation.flight_mode == mode_name
    assert connection.mav.mock_calls == []


@pytest.mark.parametrize(
    "field, invalid",
    [
        ("base_mode", None),
        ("base_mode", True),
        ("custom_mode", "4"),
        ("custom_mode", -1),
    ],
)
def test_invalid_heartbeat_removes_previous_state(
    observation_source: ObservationFixture, field: str, invalid: object
) -> None:
    drone, _, clock, messages = observation_source
    invalid_heartbeat = heartbeat()
    setattr(invalid_heartbeat, field, invalid)
    messages.extend(
        [
            heartbeat(),
            invalid_heartbeat,
            mav_message("GLOBAL_POSITION_INT", lat=0, lon=0, relative_alt=5_000),
        ]
    )
    report = FlightSupervisor(drone, clock=clock).observe()
    assert SafetyEvent.INVALID_TELEMETRY in report.events
    assert SafetyEvent.ARM_STATE_UNKNOWN in report.events
    assert report.observation is not None
    assert report.observation.armed is None


@pytest.mark.parametrize(
    "payload",
    [
        mav_message("GLOBAL_POSITION_INT", lat=0, lon=0, relative_alt=True),
        mav_message("GLOBAL_POSITION_INT", lat=0, lon=0, relative_alt=float("inf")),
        mav_message("EXTENDED_SYS_STATE", landed_state=True),
        mav_message("EXTENDED_SYS_STATE", landed_state=5),
        mav_message("STATUSTEXT", base_mode=129),
        SimpleNamespace(),
    ],
)
def test_invalid_messages_never_produce_healthy_report(
    observation_source: ObservationFixture, payload: object
) -> None:
    drone, _, clock, messages = observation_source
    messages.append(payload)
    report = FlightSupervisor(drone, clock=clock).observe()
    assert SafetyEvent.INVALID_TELEMETRY in report.events
    assert report.operator_intervention_required is True


@pytest.mark.parametrize("system, component", [(2, 1), (1, 2)])
def test_foreign_source_cannot_supply_required_heartbeat(
    observation_source: ObservationFixture, system: int, component: int
) -> None:
    drone, _, clock, messages = observation_source
    foreign = heartbeat()
    foreign.get_srcSystem = lambda: system
    foreign.get_srcComponent = lambda: component
    messages.append(foreign)
    report = FlightSupervisor(drone, clock=clock).observe()
    assert report.observation is not None
    assert report.observation.foreign_messages == 1
    assert SafetyEvent.HEARTBEAT_MISSING in report.events


def test_disarmed_and_unknown_are_distinct(
    observation_source: ObservationFixture,
) -> None:
    drone, _, clock, messages = observation_source
    messages.extend(
        [
            heartbeat(base_mode=1),
            mav_message("GLOBAL_POSITION_INT", lat=0, lon=0, relative_alt=0),
        ]
    )
    report = FlightSupervisor(drone, clock=clock).observe()
    assert report.observation is not None
    assert report.observation.armed is False
    assert SafetyEvent.UNEXPECTED_ARM_STATE in report.events
    assert SafetyEvent.ARM_STATE_UNKNOWN not in report.events


@pytest.mark.parametrize("received", [-4.0, 1.0, float("nan"), float("inf")])
def test_stale_future_and_invalid_timestamps_require_intervention(
    received: float,
) -> None:
    source = MagicMock()
    source.observe_flight.return_value = FlightObservation(
        heartbeat_received_at=received,
        flight_mode="GUIDED",
        armed=True,
        position_received_at=received,
        relative_altitude=5.0,
    )
    report = FlightSupervisor(source, clock=lambda: 0.0).observe()
    assert SafetyEvent.TELEMETRY_STALE in report.events
    assert report.operator_intervention_required is True


@pytest.mark.parametrize(
    "error, event",
    [
        (ConnectionError("Link lost"), SafetyEvent.CONNECTION_LOST),
        (OSError("Socket closed"), SafetyEvent.CONNECTION_LOST),
        (TimeoutError("Read timeout"), SafetyEvent.TELEMETRY_TIMEOUT),
        (RuntimeError("Unexpected decoder failure"), SafetyEvent.OBSERVER_ERROR),
    ],
)
def test_observer_failures_replace_previous_good_report(
    error: Exception, event: SafetyEvent
) -> None:
    source = MagicMock()
    source.observe_flight.side_effect = [
        FlightObservation(0.0, "GUIDED", True, 0.0, 5.0),
        error,
    ]
    supervisor = FlightSupervisor(source, clock=lambda: 0.0)
    assert supervisor.observe().events == (SafetyEvent.RECEIPT_HEALTHY,)
    report = supervisor.observe()
    assert report.events == (event,)
    assert report.observation is None
    assert report.operator_intervention_required is True
    assert str(error) in report.detail


def test_supervisor_rejects_wrong_snapshot_type() -> None:
    source = MagicMock()
    source.observe_flight.return_value = object()
    report = FlightSupervisor(source, clock=lambda: 0.0).observe()
    assert report.events == (SafetyEvent.OBSERVER_ERROR,)


def test_repeated_events_log_only_changes(caplog: pytest.LogCaptureFixture) -> None:
    source = MagicMock()
    source.observe_flight.return_value = FlightObservation()
    supervisor = FlightSupervisor(source, clock=lambda: 0.0)
    with caplog.at_level(logging.WARNING, logger="autonomy.flight_supervisor"):
        for _ in range(4):
            report = supervisor.observe()
    changes = [
        record
        for record in caplog.records
        if getattr(record, "event", None) == "flight_safety_observation"
    ]
    assert len(changes) == 1
    assert supervisor.last_report is report


def test_close_is_idempotent_and_does_not_close_borrowed_transport() -> None:
    source = MagicMock()
    supervisor = FlightSupervisor(source, clock=lambda: 0.0)
    assert supervisor.close().events == (SafetyEvent.OBSERVATION_STOPPED,)
    supervisor.close()
    assert supervisor.observe().events == (SafetyEvent.OBSERVATION_STOPPED,)
    source.observe_flight.assert_not_called()
    source.close.assert_not_called()


def test_shutdown_during_window_discards_healthy_result() -> None:
    source = MagicMock()
    supervisor = FlightSupervisor(source, clock=lambda: 0.0)

    def observe(timeout: float) -> FlightObservation:
        supervisor.close()
        return FlightObservation(0.0, "GUIDED", True, 0.0, 5.0)

    source.observe_flight.side_effect = observe
    report = supervisor.observe()
    assert report.events == (SafetyEvent.OBSERVATION_STOPPED,)
    assert report.observation is None


def test_observer_interruption_is_recorded_and_propagated() -> None:
    source = MagicMock()
    source.observe_flight.side_effect = KeyboardInterrupt()
    supervisor = FlightSupervisor(source, clock=lambda: 0.0)
    with pytest.raises(KeyboardInterrupt):
        supervisor.observe()
    assert supervisor.last_report is not None
    assert supervisor.last_report.operator_intervention_required is True
    source.observe_flight.side_effect = None
    source.observe_flight.return_value = FlightObservation()
    assert SafetyEvent.HEARTBEAT_MISSING in supervisor.observe().events


def test_observation_busy_does_not_consume_controller_telemetry(
    observation_source: ObservationFixture,
) -> None:
    drone, connection, clock, _ = observation_source
    supervisor = FlightSupervisor(drone, clock=clock)
    with drone.telemetry_access.claim("controller"):
        report = supervisor.observe()
    assert report.events == (SafetyEvent.OBSERVATION_BUSY,)
    connection.recv_match.assert_not_called()


def test_nested_supervisor_poll_is_rejected_without_a_second_read() -> None:
    source = MagicMock()
    supervisor = FlightSupervisor(source, clock=lambda: 0.0)

    def observe(timeout: float) -> FlightObservation:
        assert supervisor.observe().events == (SafetyEvent.OBSERVATION_BUSY,)
        return FlightObservation()

    source.observe_flight.side_effect = observe
    supervisor.observe()
    source.observe_flight.assert_called_once()


@pytest.mark.parametrize("attribute", ["armed", "flight_mode"])
def test_observation_snapshots_are_immutable(attribute: str) -> None:
    observation = FlightObservation()
    with pytest.raises(FrozenInstanceError):
        setattr(observation, attribute, True)
    assert replace(observation, armed=True).source_age_verified is False


@pytest.mark.parametrize(
    "invalid", [0, -1, True, None, "1", float("nan"), float("inf")]
)
def test_invalid_observation_duration_performs_no_io(invalid: object) -> None:
    source = MagicMock()
    supervisor = FlightSupervisor(source)
    with pytest.raises(ValueError, match="Observation duration"):
        supervisor.observe(cast(float, invalid))
    source.observe_flight.assert_not_called()


def test_observer_transport_failure_releases_controller_ownership(
    observation_source: ObservationFixture,
) -> None:
    drone, connection, clock, _ = observation_source
    connection.recv_match.side_effect = ConnectionError("Receiver unavailable")
    report = FlightSupervisor(drone, clock=clock).observe()
    assert report.events == (SafetyEvent.CONNECTION_LOST,)
    with drone.telemetry_access.claim("controller"):
        pass
    assert connection.mav.mock_calls == []


def test_recent_receipt_does_not_verify_old_source_data(
    observation_source: ObservationFixture,
) -> None:
    drone, _, clock, messages = observation_source
    messages.extend(
        [
            heartbeat(),
            mav_message(
                "GLOBAL_POSITION_INT", lat=0, lon=0, relative_alt=5_000, time_boot_ms=0
            ),
        ]
    )
    report = FlightSupervisor(drone, clock=clock).observe()
    assert report.events == (SafetyEvent.RECEIPT_HEALTHY,)
    assert report.observation is not None
    assert report.observation.source_age_verified is False


@pytest.mark.parametrize("invalid", [None, True, float("nan"), float("inf")])
def test_position_timestamp_without_valid_altitude_is_not_healthy(
    invalid: object,
) -> None:
    source = MagicMock()
    source.observe_flight.return_value = FlightObservation(
        heartbeat_received_at=0.0,
        flight_mode="GUIDED",
        armed=True,
        position_received_at=0.0,
        relative_altitude=cast(float, invalid),
    )
    report = FlightSupervisor(source, clock=lambda: 0.0).observe()
    assert SafetyEvent.INVALID_TELEMETRY in report.events
    assert report.operator_intervention_required is True
