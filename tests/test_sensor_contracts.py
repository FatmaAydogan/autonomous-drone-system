"""Synthetic scalar and timing contracts; no sensor hardware assumptions."""

from dataclasses import FrozenInstanceError, replace
from typing import Any

import pytest

from sensors.contracts import (
    SensorAvailability,
    SensorError,
    SensorIdentity,
    SensorMeasurement,
    SensorObservation,
    SensorStatus,
    sensor_availability,
)


def observation(**changes: Any) -> SensorObservation:
    fields: dict[str, Any] = {
        "identity": SensorIdentity("synthetic-1", "synthetic-scalar", "fake-producer"),
        "received_at": 10.0,
        "status": SensorStatus.AVAILABLE,
        "measurements": (SensorMeasurement("sample", 2.5, "declared-unit"),),
    }
    fields.update(changes)
    return SensorObservation(**fields)


def test_valid_snapshot_preserves_values_identity_and_unverified_source_time() -> None:
    value = observation(
        measured_at=1_000_000.0,
        measurement_clock="independent-clock",
        message_id="frame-7",
    )
    result = sensor_availability(value, now=10.5, max_receipt_age=1)
    assert result.available and result.observation is value
    assert value.received_at == 10
    assert value.measured_at == 1_000_000
    assert value.measurement_clock == "independent-clock"
    assert value.message_id == "frame-7"
    assert value.measurements[0].value == 2.5
    assert result.source_age_verified is value.source_age_verified is False


@pytest.mark.parametrize("field", ["sensor_id", "sensor_type", "source_id"])
@pytest.mark.parametrize(
    "bad,exception",
    [
        (None, TypeError),
        (True, TypeError),
        (1, TypeError),
        ("", ValueError),
        (" \t", ValueError),
    ],
)
def test_missing_or_invalid_identity(
    field: str, bad: Any, exception: type[Exception]
) -> None:
    fields = {"sensor_id": "id", "sensor_type": "synthetic", "source_id": "producer"}
    fields[field] = bad
    with pytest.raises(exception):
        SensorIdentity(**fields)


@pytest.mark.parametrize("bad", [None, True, False, "2", [], object()])
def test_unsupported_scalar_type(bad: Any) -> None:
    with pytest.raises(TypeError):
        SensorMeasurement("sample", bad, "declared-unit")


@pytest.mark.parametrize(
    "bad", [float("nan"), float("inf"), float("-inf"), 10**1000, -(10**1000)]
)
def test_nonfinite_or_unrepresentable_scalar_is_value_error(bad: float) -> None:
    with pytest.raises(ValueError):
        SensorMeasurement("sample", bad, "declared-unit")


@pytest.mark.parametrize("value", [-1, 0, 2, 1.25])
def test_normal_scalar_numbers_preserved_without_coercion(value: float) -> None:
    measurement = SensorMeasurement("sample", value, "declared-unit")
    assert measurement.value is value


@pytest.mark.parametrize("field", ["name", "unit"])
@pytest.mark.parametrize(
    "bad,exception",
    [(None, TypeError), (True, TypeError), ("", ValueError), (" ", ValueError)],
)
def test_measurement_metadata_rejected(
    field: str, bad: Any, exception: type[Exception]
) -> None:
    fields: dict[str, Any] = {"name": "sample", "value": 1, "unit": "declared-unit"}
    fields[field] = bad
    with pytest.raises(exception):
        SensorMeasurement(**fields)


@pytest.mark.parametrize("field", ["received_at", "measured_at"])
@pytest.mark.parametrize(
    "bad,exception",
    [
        (True, TypeError),
        ("10", TypeError),
        ([], TypeError),
        (-1, ValueError),
        (float("nan"), ValueError),
        (float("inf"), ValueError),
        (float("-inf"), ValueError),
        (10**1000, ValueError),
        (-(10**1000), ValueError),
    ],
)
def test_invalid_timestamps(field: str, bad: Any, exception: type[Exception]) -> None:
    fields = {field: bad}
    if field == "measured_at":
        fields["measurement_clock"] = "independent"
    with pytest.raises(exception):
        observation(**fields)


@pytest.mark.parametrize(
    "fields,exception",
    [
        ({"received_at": None}, ValueError),
        ({"identity": None}, TypeError),
        ({"identity": "sensor"}, TypeError),
        ({"status": "AVAILABLE"}, TypeError),
        ({"measurements": []}, TypeError),
        ({"measurements": (object(),)}, TypeError),
        ({"measurements": ()}, ValueError),
        ({"measured_at": 10}, ValueError),
        ({"measurement_clock": "source"}, ValueError),
        ({"measured_at": 10, "measurement_clock": ""}, ValueError),
        ({"measured_at": 10, "measurement_clock": True}, TypeError),
        ({"message_id": ""}, ValueError),
        ({"message_id": True}, TypeError),
        ({"error": "error"}, TypeError),
        ({"error": SensorError("DECODING", "synthetic invalid sample")}, ValueError),
    ],
)
def test_inconsistent_observation_contract_rejected(
    fields: dict[str, Any], exception: type[Exception]
) -> None:
    with pytest.raises(exception):
        observation(**fields)


def test_duplicate_measurement_names_rejected() -> None:
    item = SensorMeasurement("sample", 1, "declared-unit")
    with pytest.raises(ValueError):
        observation(measurements=(item, item))


@pytest.mark.parametrize(
    "status",
    [
        SensorStatus.MISSING,
        SensorStatus.INVALID,
        SensorStatus.UNAVAILABLE,
        SensorStatus.ERROR,
    ],
)
def test_nonavailable_observation_never_exposes_measurement_and_preserves_error(
    status: SensorStatus,
) -> None:
    error = SensorError("SYNTHETIC_FAILURE", "synthetic diagnostic")
    value = observation(status=status, measurements=(), error=error)
    result = sensor_availability(value, now=10, max_receipt_age=1)
    assert not result.available and result.observation is None
    assert result.reason == status.name
    assert result.error is error
    with pytest.raises(ValueError):
        observation(status=status, error=error)


@pytest.mark.parametrize("status", [SensorStatus.INVALID, SensorStatus.ERROR])
def test_invalid_and_error_states_require_explicit_diagnostic(
    status: SensorStatus,
) -> None:
    with pytest.raises(ValueError):
        observation(status=status, measurements=())


def test_missing_and_unavailable_can_be_reported_without_fabricated_error() -> None:
    for status in (SensorStatus.MISSING, SensorStatus.UNAVAILABLE):
        assert not sensor_availability(
            observation(status=status, measurements=()), now=10, max_receipt_age=1
        ).available
    result = sensor_availability(None, now=10, max_receipt_age=1)
    assert not result.available and result.reason == "MISSING" and result.error is None


@pytest.mark.parametrize(
    "now,available,reason",
    [
        (9, False, "FUTURE_RECEIPT"),
        (10, True, None),
        (11, True, None),
        (11.0001, False, "STALE"),
    ],
)
def test_receipt_age_boundary(now: float, available: bool, reason: str | None) -> None:
    value = observation()
    result = sensor_availability(value, now=now, max_receipt_age=1)
    assert result.available is available and result.reason == reason
    assert result.observation is (value if available else None)
    assert value.received_at == 10
    assert not result.source_age_verified


@pytest.mark.parametrize("field", ["now", "max_receipt_age"])
@pytest.mark.parametrize(
    "bad,exception",
    [
        (True, TypeError),
        (None, TypeError),
        ("1", TypeError),
        (-1, ValueError),
        (float("nan"), ValueError),
        (float("inf"), ValueError),
        (float("-inf"), ValueError),
        (10**1000, ValueError),
        (-(10**1000), ValueError),
    ],
)
def test_bad_freshness_inputs_raise_without_healthy_result(
    field: str, bad: Any, exception: type[Exception]
) -> None:
    fields: dict[str, Any] = {"now": 10, "max_receipt_age": 1}
    fields[field] = bad
    with pytest.raises(exception):
        sensor_availability(observation(), **fields)


def test_zero_clock_valid_but_zero_age_budget_rejected() -> None:
    assert sensor_availability(
        observation(received_at=0), now=0, max_receipt_age=1
    ).available
    with pytest.raises(ValueError):
        sensor_availability(None, now=0, max_receipt_age=0)


@pytest.mark.parametrize("value", [0, 2.5, 10**300])
def test_finite_source_time_does_not_prove_source_freshness(value: float) -> None:
    obs = observation(measured_at=value, measurement_clock="producer-declared")
    assert not obs.source_age_verified
    assert not sensor_availability(obs, now=10, max_receipt_age=1).source_age_verified


@pytest.mark.parametrize("field", ["code", "message"])
@pytest.mark.parametrize(
    "bad,exception", [(None, TypeError), (1, TypeError), ("", ValueError)]
)
def test_invalid_error_fields(field: str, bad: Any, exception: type[Exception]) -> None:
    fields = {"code": "SYNTHETIC", "message": "synthetic diagnostic"}
    fields[field] = bad
    with pytest.raises(exception):
        SensorError(**fields)


def test_snapshot_and_nested_values_are_immutable_and_detached_from_list() -> None:
    original = [SensorMeasurement("sample", 1, "declared-unit")]
    obs = observation(measurements=tuple(original), error=None)
    result = sensor_availability(obs, now=10, max_receipt_age=1)
    original.append(SensorMeasurement("different", 2, "declared-unit"))
    assert len(obs.measurements) == 1
    for obj, field, value in [
        (obs, "received_at", 12),
        (obs.identity, "sensor_id", "changed"),
        (obs.measurements[0], "value", 9),
        (result, "reason", "bypass"),
        (SensorError("CODE", "message"), "code", "other"),
    ]:
        with pytest.raises(FrozenInstanceError):
            setattr(obj, field, value)
        assert not hasattr(obj, "__dict__")
    assert not sensor_availability(obs, now=12, max_receipt_age=1).available
    assert result.available  # Earlier assessment is a snapshot, not a cache lease.
    with pytest.raises(ValueError):
        replace(obs, measurements=())


@pytest.mark.parametrize(
    "fields,exception",
    [
        ({}, ValueError),
        ({"observation": "fake"}, TypeError),
        (
            {"observation": observation(status=SensorStatus.MISSING, measurements=())},
            ValueError,
        ),
        ({"observation": observation(), "reason": "STALE"}, ValueError),
        (
            {"observation": observation(), "error": SensorError("CODE", "message")},
            ValueError,
        ),
        ({"reason": ""}, ValueError),
        ({"reason": 1}, TypeError),
        ({"reason": "ERROR", "error": ValueError("raw")}, TypeError),
    ],
)
def test_availability_rejects_inconsistent_construction(
    fields: dict[str, Any], exception: type[Exception]
) -> None:
    with pytest.raises(exception):
        SensorAvailability(**fields)


@pytest.mark.parametrize(
    "status",
    [
        SensorStatus.MISSING,
        SensorStatus.INVALID,
        SensorStatus.UNAVAILABLE,
        SensorStatus.ERROR,
    ],
)
def test_unavailable_status_does_not_invent_transport_receipt(
    status: SensorStatus,
) -> None:
    error = SensorError("NO_SAMPLE", "synthetic source did not supply a sample")
    value = observation(received_at=None, status=status, measurements=(), error=error)
    result = sensor_availability(value, now=10, max_receipt_age=1)
    assert value.received_at is None
    assert not result.available and result.observation is None and result.error is error


def test_known_receipt_for_status_record_is_still_validated() -> None:
    with pytest.raises(ValueError):
        observation(
            received_at=float("nan"), status=SensorStatus.MISSING, measurements=()
        )
