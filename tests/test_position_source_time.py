"""Validate preserved source timestamps without claiming source freshness."""

import pytest

from telemetry.flight_observation import PositionSnapshot


def position(**changes):
    values = {
        "latitude": 38.0,
        "longitude": 29.0,
        "relative_altitude_m": 5.0,
        "system_id": 1,
        "component_id": 1,
        "received_at": 10.0,
    }
    values.update(changes)
    return PositionSnapshot(**values)


def test_legacy_position_has_unknown_source_time():
    result = PositionSnapshot(38.0, 29.0, 5.0, 1, 1, 10.0)

    assert result.time_boot_ms is None
    assert not result.source_age_verified


@pytest.mark.parametrize("timestamp", [0, 123456, 2**32 - 1])
def test_source_timestamp_is_preserved(timestamp):
    result = position(time_boot_ms=timestamp)

    assert result.time_boot_ms == timestamp
    assert result.received_at == 10.0
    assert not result.source_age_verified


@pytest.mark.parametrize(
    "timestamp",
    [True, False, -1, 2**32, 1.5, "100", float("nan"), float("inf")],
)
def test_invalid_source_timestamp_is_rejected(timestamp):
    with pytest.raises(ValueError, match="time_boot_ms"):
        position(time_boot_ms=timestamp)
def observe_position_message(monkeypatch, message):
    """Deliver one message within a deterministic observation window."""
    from unittest.mock import MagicMock

    from autonomy.drone_controller import DroneController

    controller = DroneController()
    connection = MagicMock()
    connection.target_system = 1
    connection.target_component = 1
    connection.recv_match.return_value = message
    controller.connection = connection

    # Deadline=11; one receipt at 10.2; next loop check ends the window.
    times = iter((10.0, 10.1, 10.2, 11.0))
    monkeypatch.setattr(
        "autonomy.drone_controller.time.monotonic",
        lambda: next(times),
    )

    result = controller.observe_flight(timeout=1.0)

    connection.recv_match.assert_called_once()
    assert connection.mav.mock_calls == []
    return result


def position_message(**changes):
    from types import SimpleNamespace

    fields = {
        "get_srcSystem": lambda: 1,
        "get_srcComponent": lambda: 1,
        "get_type": lambda: "GLOBAL_POSITION_INT",
        "lat": 380_000_000,
        "lon": 290_000_000,
        "relative_alt": 5000,
    }
    fields.update(changes)
    return SimpleNamespace(**fields)


@pytest.mark.parametrize("timestamp", [0, 123456, 2**32 - 1])
def test_observer_preserves_source_and_local_times(monkeypatch, timestamp):
    result = observe_position_message(
        monkeypatch,
        position_message(time_boot_ms=timestamp),
    )

    assert result.invalid_messages == 0
    assert result.position is not None
    assert result.position.time_boot_ms == timestamp
    assert result.position.received_at == 10.2
    assert result.position_received_at == 10.2
    assert result.relative_altitude == 5.0
    assert not result.position.source_age_verified


def test_observer_preserves_unknown_source_time(monkeypatch):
    result = observe_position_message(monkeypatch, position_message())

    assert result.invalid_messages == 0
    assert result.position is not None
    assert result.position.time_boot_ms is None
    assert not result.position.source_age_verified


@pytest.mark.parametrize(
    "timestamp",
    [True, False, -1, 2**32, 1.5, "100", float("nan"), float("inf")],
)
def test_observer_rejects_invalid_source_time(monkeypatch, timestamp):
    result = observe_position_message(
        monkeypatch,
        position_message(time_boot_ms=timestamp),
    )

    assert result.invalid_messages == 1
    assert result.position is None
    assert result.position_received_at is None
    assert result.relative_altitude is None


def test_foreign_source_timestamp_is_not_consumed(monkeypatch):
    result = observe_position_message(
        monkeypatch,
        position_message(
            get_srcSystem=lambda: 2,
            time_boot_ms=-1,
        ),
    )

    assert result.foreign_messages == 1
    assert result.invalid_messages == 0
    assert result.position is None