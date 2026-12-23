"""Synthetic outputs test provenance and timing, not perception accuracy."""

from dataclasses import FrozenInstanceError, replace
from typing import Any

import pytest

from perception.contracts import (
    PerceptionAvailability,
    PerceptionResult,
    PerceptionSource,
    ProcessingMetadata,
    perception_availability,
)
from sensors.contracts import (
    SensorError,
    SensorIdentity,
    SensorMeasurement,
    SensorObservation,
    SensorStatus,
)


def source(
    *,
    source_id: str = "producer-1",
    sensor_id: str = "sample",
    received_at: float | None = 10,
    **changes: Any,
) -> SensorObservation:
    fields: dict[str, Any] = {
        "identity": SensorIdentity(sensor_id, "synthetic", source_id),
        "received_at": received_at,
        "status": SensorStatus.AVAILABLE,
        "measurements": (SensorMeasurement("input", 1, "declared-unit"),),
    }
    fields.update(changes)
    return SensorObservation(**fields)


def result(**changes: Any) -> PerceptionResult:
    fields: dict[str, Any] = {
        "result_id": "synthetic-result",
        "status": SensorStatus.AVAILABLE,
        "processing": ProcessingMetadata(
            "synthetic-processor", 10, 10.5, "test-version"
        ),
        "provenance": (source(),),
        "measurements": (SensorMeasurement("declared-output", 2, "declared-unit"),),
    }
    fields.update(changes)
    return PerceptionResult(**fields)


def assess(
    value: PerceptionResult | None,
    *,
    now: float = 11,
    input_age: float = 2,
    output_age: float = 1,
) -> PerceptionAvailability:
    return perception_availability(
        value, now=now, max_receipt_age=input_age, max_result_age=output_age
    )


def test_valid_result_keeps_original_provenance_and_unknown_source_age() -> None:
    original = source(
        measured_at=1_000_000, measurement_clock="independent-source-clock"
    )
    value = result(provenance=(original,), received_at=10.75)
    available = assess(value)
    assert available.available and available.result is value
    assert value.provenance[0] is original
    assert original.received_at == 10 and original.measured_at == 1_000_000
    assert value.received_at == 10.75 and value.processing.completed_at == 10.5
    assert available.source_age_verified is value.source_age_verified is False


@pytest.mark.parametrize("field", ["processor_id", "version"])
@pytest.mark.parametrize(
    "bad,exception",
    [(True, TypeError), (1, TypeError), ("", ValueError), (" ", ValueError)],
)
def test_invalid_processing_identity(
    field: str, bad: Any, exception: type[Exception]
) -> None:
    fields: dict[str, Any] = {
        "processor_id": "id",
        "started_at": 0,
        "completed_at": 1,
        "version": "v",
    }
    fields[field] = bad
    with pytest.raises(exception):
        ProcessingMetadata(**fields)


@pytest.mark.parametrize("field", ["started_at", "completed_at"])
@pytest.mark.parametrize(
    "bad,exception",
    [
        (True, TypeError),
        ("1", TypeError),
        ([], TypeError),
        (-1, ValueError),
        (float("nan"), ValueError),
        (float("inf"), ValueError),
        (float("-inf"), ValueError),
        (10**1000, ValueError),
        (-(10**1000), ValueError),
    ],
)
def test_invalid_processing_times(
    field: str, bad: Any, exception: type[Exception]
) -> None:
    fields: dict[str, Any] = {"processor_id": "id", "started_at": 0, "completed_at": 1}
    fields[field] = bad
    with pytest.raises(exception):
        ProcessingMetadata(**fields)


@pytest.mark.parametrize("started,completed", [(None, 1), (2, 1)])
def test_processing_clock_order_rejected(
    started: float | None, completed: float
) -> None:
    with pytest.raises(ValueError):
        ProcessingMetadata("id", started, completed)


@pytest.mark.parametrize(
    "bad,exception",
    [
        (None, TypeError),
        (True, TypeError),
        (1, TypeError),
        ("", ValueError),
        (" ", ValueError),
    ],
)
def test_invalid_result_identity(bad: Any, exception: type[Exception]) -> None:
    with pytest.raises(exception):
        result(result_id=bad)


@pytest.mark.parametrize(
    "fields,exception",
    [
        ({"status": True}, TypeError),
        ({"status": "AVAILABLE"}, TypeError),
        ({"processing": None}, TypeError),
        ({"processing": "processing"}, TypeError),
        ({"provenance": None}, TypeError),
        ({"provenance": []}, TypeError),
        ({"provenance": (object(),)}, TypeError),
        ({"provenance": ()}, ValueError),
        ({"processing": ProcessingMetadata("id", None, None)}, ValueError),
        ({"measurements": []}, TypeError),
        ({"measurements": (None,)}, TypeError),
        ({"measurements": ()}, ValueError),
        ({"error": "error"}, TypeError),
        ({"error": SensorError("CODE", "synthetic")}, ValueError),
        ({"received_at": True}, TypeError),
        ({"received_at": "1"}, TypeError),
        ({"received_at": -1}, ValueError),
        ({"received_at": float("nan")}, ValueError),
        ({"received_at": float("inf")}, ValueError),
        ({"received_at": 10**1000}, ValueError),
        ({"received_at": -(10**1000)}, ValueError),
        ({"received_at": 10.25}, ValueError),
    ],
)
def test_inconsistent_result_rejected(
    fields: dict[str, Any], exception: type[Exception]
) -> None:
    with pytest.raises(exception):
        result(**fields)


def test_duplicate_output_names_rejected() -> None:
    measurement = SensorMeasurement("same", 1, "declared-unit")
    with pytest.raises(ValueError):
        result(measurements=(measurement, measurement))


@pytest.mark.parametrize(
    "bad", [float("nan"), float("inf"), float("-inf"), 10**1000, -(10**1000)]
)
def test_invalid_derived_measurement_cannot_be_exposed(bad: float) -> None:
    with pytest.raises(ValueError):
        result(measurements=(SensorMeasurement("derived", bad, "declared-unit"),))


@pytest.mark.parametrize(
    "status",
    [
        SensorStatus.MISSING,
        SensorStatus.INVALID,
        SensorStatus.UNAVAILABLE,
        SensorStatus.ERROR,
    ],
)
def test_unhealthy_source_cannot_support_available_result(status: SensorStatus) -> None:
    invalid = source(
        status=status,
        received_at=None,
        measurements=(),
        error=SensorError("INPUT", "synthetic"),
    )
    with pytest.raises(ValueError, match="provenance"):
        result(provenance=(invalid,))


def test_source_after_result_completion_is_invalid_provenance() -> None:
    with pytest.raises(ValueError, match="provenance"):
        result(provenance=(source(received_at=11),))


@pytest.mark.parametrize("changed_type", [False, True])
def test_repeated_source_identity_never_implies_fusion(changed_type: bool) -> None:
    first = source()
    second = source()
    if changed_type:
        second = replace(
            second, identity=SensorIdentity("sample", "other-type", "producer-1")
        )
    with pytest.raises(ValueError, match="uniquely"):
        result(provenance=(first, second))


def test_independent_sources_keep_identity_time_and_measurement_clock_without_priority() -> (
    None
):
    first = source(
        source_id="a", received_at=9, measured_at=9000, measurement_clock="a-clock"
    )
    second = source(
        source_id="b", received_at=10, measured_at=0, measurement_clock="b-clock"
    )
    value = result(provenance=(second, first))
    assert assess(value, input_age=2).available
    assert value.provenance == (second, first)
    assert [item.identity.source_id for item in value.provenance] == ["b", "a"]
    assert [item.measured_at for item in value.provenance] == [0, 9000]
    expired = assess(value, input_age=1.5)
    assert (
        not expired.available
        and expired.result is None
        and expired.reason == "SOURCE_STALE"
    )
    assert value.provenance == (second, first)


@pytest.mark.parametrize(
    "status",
    [
        SensorStatus.MISSING,
        SensorStatus.INVALID,
        SensorStatus.UNAVAILABLE,
        SensorStatus.ERROR,
    ],
)
def test_unavailable_results_preserve_error_without_output(
    status: SensorStatus,
) -> None:
    error = SensorError("SYNTHETIC", "synthetic processing failure")
    value = result(
        status=status,
        processing=ProcessingMetadata("id", None, None),
        provenance=(),
        measurements=(),
        error=error,
    )
    available = assess(value)
    assert not available.available and available.result is None
    assert available.reason == status.name and available.error is error
    with pytest.raises(ValueError):
        result(status=status, error=error)


@pytest.mark.parametrize("status", [SensorStatus.INVALID, SensorStatus.ERROR])
def test_error_states_require_diagnostic(status: SensorStatus) -> None:
    with pytest.raises(ValueError):
        result(status=status, measurements=())


def test_none_result_is_missing_without_inventing_metadata() -> None:
    available = assess(None)
    assert (
        not available.available
        and available.result is None
        and available.reason == "MISSING"
    )


@pytest.mark.parametrize(
    "now,reason",
    [(10.25, "FUTURE_RESULT"), (10.5, None), (11.5, None), (11.5001, "STALE_RESULT")],
)
def test_result_age_boundary(now: float, reason: str | None) -> None:
    available = assess(result(), now=now)
    assert available.reason == reason and available.available is (reason is None)
    if reason:
        assert available.result is None


def test_future_result_delivery_is_unavailable() -> None:
    available = assess(result(received_at=12), now=11)
    assert not available.available and available.reason == "FUTURE_RECEIPT"


def test_new_processing_or_delivery_never_rejuvenates_old_sensor_receipt() -> None:
    value = result(processing=ProcessingMetadata("id", 100, 101), received_at=102)
    available = assess(value, now=102, input_age=2, output_age=10)
    assert not available.available and available.reason == "SOURCE_STALE"
    assert value.provenance[0].received_at == 10


@pytest.mark.parametrize("field", ["now", "max_receipt_age", "max_result_age"])
@pytest.mark.parametrize(
    "bad,exception",
    [
        (None, TypeError),
        (True, TypeError),
        ("1", TypeError),
        (-1, ValueError),
        (float("nan"), ValueError),
        (float("inf"), ValueError),
        (float("-inf"), ValueError),
        (10**1000, ValueError),
        (-(10**1000), ValueError),
    ],
)
def test_bad_clock_or_age_budget_never_returns_available(
    field: str, bad: Any, exception: type[Exception]
) -> None:
    fields: dict[str, Any] = {"now": 11, "max_receipt_age": 2, "max_result_age": 1}
    fields[field] = bad
    with pytest.raises(exception):
        perception_availability(result(), **fields)


@pytest.mark.parametrize("field", ["max_receipt_age", "max_result_age"])
def test_zero_age_budget_rejected(field: str) -> None:
    fields = {"now": 11, "max_receipt_age": 2, "max_result_age": 1}
    fields[field] = 0
    with pytest.raises(ValueError):
        perception_availability(result(), **fields)


@pytest.mark.parametrize("bad", [True, "result", object()])
def test_wrong_result_type_rejected(bad: Any) -> None:
    with pytest.raises(TypeError):
        assess(bad)


@pytest.mark.parametrize(
    "fields,exception",
    [
        ({}, ValueError),
        ({"result": "fake"}, TypeError),
        ({"result": result(status=SensorStatus.MISSING, measurements=())}, ValueError),
        ({"result": result(), "reason": "STALE"}, ValueError),
        ({"result": result(), "error": SensorError("CODE", "synthetic")}, ValueError),
        ({"reason": ""}, ValueError),
        ({"reason": True}, TypeError),
        ({"reason": "ERROR", "error": "fake"}, TypeError),
    ],
)
def test_availability_contract_rejects_contradictions(
    fields: dict[str, Any], exception: type[Exception]
) -> None:
    with pytest.raises(exception):
        PerceptionAvailability(**fields)


def test_nested_processing_result_and_availability_are_immutable() -> None:
    value = result()
    available = assess(value)
    for obj, field, change in [
        (value, "result_id", "changed"),
        (value.processing, "completed_at", 100),
        (available, "reason", "bypass"),
    ]:
        with pytest.raises(FrozenInstanceError):
            setattr(obj, field, change)
        assert not hasattr(obj, "__dict__")
    assert not assess(value, now=100).available
    assert available.available  # Prior snapshot does not grant later authority.


def test_cached_perception_protocol_and_error_propagation() -> None:
    value = result()

    class Cached:
        def latest_result(self) -> PerceptionResult | None:
            return value

    cached: PerceptionSource = Cached()
    assert assess(cached.latest_result()).result is value
    assert not assess(cached.latest_result(), now=100).available
    error = RuntimeError("synthetic processor failure")

    class Failed:
        def latest_result(self) -> PerceptionResult | None:
            raise error

    failed: PerceptionSource = Failed()
    with pytest.raises(RuntimeError) as caught:
        assess(failed.latest_result())
    assert caught.value is error


@pytest.mark.parametrize(
    "buffer", [b"\x00\x01", bytearray(b"\x00\x01"), memoryview(b"\x00\x01")]
)
def test_image_buffers_are_not_scalar_measurements(buffer: Any) -> None:
    with pytest.raises(TypeError):
        result(measurements=(SensorMeasurement("image", buffer, "undeclared-format"),))
