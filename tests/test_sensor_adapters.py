"""Adapters consume existing values only, never shared transport messages."""

from dataclasses import FrozenInstanceError
from typing import Any, cast

import pytest

from sensors.adapters import position_snapshot_to_sensor
from sensors.contracts import SensorObservation, SensorSource, sensor_availability
from telemetry.flight_observation import PositionSnapshot


def test_position_adapter_preserves_units_source_and_original_receipt() -> None:
    original = PositionSnapshot(38, 29, -2.5, 42, 7, 10)
    value = position_snapshot_to_sensor(original, sensor_id="position-stream")
    assert value.identity.sensor_id == "position-stream"
    assert value.identity.sensor_type == "GLOBAL_POSITION_INT"
    assert value.identity.source_id == "mavlink:42:7"
    assert value.received_at == original.received_at
    assert value.measured_at is value.measurement_clock is value.message_id is None
    assert not value.source_age_verified
    assert [(item.name, item.value, item.unit) for item in value.measurements] == [
        ("latitude", 38, "deg"),
        ("longitude", 29, "deg"),
        ("relative_altitude_home", -2.5, "m"),
    ]
    with pytest.raises(FrozenInstanceError):
        cast(Any, value).received_at = 20
    assert original.received_at == 10
    assert not sensor_availability(value, now=12, max_receipt_age=1).available


@pytest.mark.parametrize("bad", [None, True, "position", object()])
def test_adapter_rejects_other_input_types(bad: Any) -> None:
    with pytest.raises(TypeError):
        position_snapshot_to_sensor(bad, sensor_id="id")


@pytest.mark.parametrize(
    "bad,exception",
    [(None, TypeError), (True, TypeError), ("", ValueError), (" ", ValueError)],
)
def test_adapter_requires_explicit_sensor_identity(
    bad: Any, exception: type[Exception]
) -> None:
    with pytest.raises(exception):
        position_snapshot_to_sensor(PositionSnapshot(0, 0, 0, 1, 1, 0), sensor_id=bad)


@pytest.mark.parametrize(
    "field,bad",
    [
        ("latitude", 10**1000),
        ("longitude", -(10**1000)),
        ("relative_altitude_m", 10**1000),
        ("received_at", 10**1000),
        ("received_at", float("nan")),
        ("latitude", True),
        ("system_id", True),
        ("component_id", 0),
    ],
)
def test_adapter_reuses_snapshot_validation_even_if_python_freeze_was_bypassed(
    field: str, bad: object
) -> None:
    original = PositionSnapshot(0, 0, 0, 1, 1, 0)
    object.__setattr__(original, field, bad)
    with pytest.raises(ValueError):
        position_snapshot_to_sensor(original, sensor_id="id")


@pytest.mark.parametrize(
    "lat,lon,alt",
    [(-90, -180, -(2**31) / 1000), (90, 180, (2**31 - 1) / 1000), (0, 0, 0)],
)
def test_adapter_preserves_existing_exact_position_boundaries(
    lat: float, lon: float, alt: float
) -> None:
    value = position_snapshot_to_sensor(
        PositionSnapshot(lat, lon, alt, 1, 1, 0), sensor_id="id"
    )
    assert [m.value for m in value.measurements] == [lat, lon, alt]


def test_cached_adapter_source_returns_same_snapshot_without_renewing_receipt() -> None:
    value = position_snapshot_to_sensor(
        PositionSnapshot(0, 0, 0, 1, 1, 10), sensor_id="id"
    )

    class CachedPositionSource:
        def latest_observation(self) -> SensorObservation | None:
            return value

    source: SensorSource = CachedPositionSource()
    assert source.latest_observation() is value
    assert sensor_availability(
        source.latest_observation(), now=10, max_receipt_age=1
    ).available
    assert not sensor_availability(
        source.latest_observation(), now=12, max_receipt_age=1
    ).available
    assert value.received_at == 10
