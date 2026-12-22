"""Derived scalar outputs with explicit immutable observation provenance.

All local receipt/processing times must share the caller's monotonic origin.
Source measurement clocks remain separate and unverified. No inference, fusion,
transport access, source selection or mission lifecycle is implemented here.
"""

from dataclasses import dataclass
from typing import Protocol

from sensors.contracts import (
    SensorError,
    SensorMeasurement,
    SensorObservation,
    SensorStatus,
    _number,
    _text,
    _validate_measurements,
    _validate_payload,
    sensor_availability,
)


@dataclass(frozen=True, slots=True)
class ProcessingMetadata:
    """Producer-declared processing identity and local timing, not accuracy."""

    processor_id: str
    started_at: float | None
    completed_at: float | None
    version: str | None = None

    def __post_init__(self) -> None:
        _text(self.processor_id, "processor identity")
        if self.version is not None:
            _text(self.version, "processor version")
        for name in ("started_at", "completed_at"):
            value = getattr(self, name)
            if value is not None:
                _number(value, name, minimum=0)
        if self.completed_at is not None and (
            self.started_at is None or self.completed_at < self.started_at
        ):
            raise ValueError("Processing completion requires an earlier/equal start.")


@dataclass(frozen=True, slots=True)
class PerceptionResult:
    """A declared derived output, not evidence of semantic/calibrated perception.

    Provenance retains each source identity and its original timestamps. A
    result's optional received_at is its actual delivery time, not a replacement
    for source receipt or processing completion. No source timestamp is invented.
    """

    result_id: str
    status: SensorStatus
    processing: ProcessingMetadata
    provenance: tuple[SensorObservation, ...] = ()
    measurements: tuple[SensorMeasurement, ...] = ()
    received_at: float | None = None
    error: SensorError | None = None

    def __post_init__(self) -> None:
        _text(self.result_id, "result identity")
        if not isinstance(self.status, SensorStatus):
            raise TypeError("Result requires a SensorStatus.")
        if not isinstance(self.processing, ProcessingMetadata):
            raise TypeError("Result requires ProcessingMetadata.")
        if not isinstance(self.provenance, tuple) or any(
            not isinstance(item, SensorObservation) for item in self.provenance
        ):
            raise TypeError("Provenance must be a tuple of SensorObservation.")
        keys = [
            (item.identity.source_id, item.identity.sensor_id)
            for item in self.provenance
        ]
        if len(set(keys)) != len(keys):
            raise ValueError("Provenance must identify independent sources uniquely.")
        _validate_measurements(self.measurements)
        _validate_payload(self.status, self.measurements, self.error)
        if self.received_at is not None:
            _number(self.received_at, "result receipt time", minimum=0)
            if (
                self.processing.completed_at is not None
                and self.received_at < self.processing.completed_at
            ):
                raise ValueError("Result receipt cannot predate completion.")
        if self.status is SensorStatus.AVAILABLE:
            completed_at = self.processing.completed_at
            if completed_at is None or not self.provenance:
                raise ValueError(
                    "Available results need completed processing and provenance."
                )
            for observation in self.provenance:
                if (
                    observation.status is not SensorStatus.AVAILABLE
                    or observation.received_at is None
                    or observation.received_at > completed_at
                ):
                    raise ValueError("Available result has invalid source provenance.")

    @property
    def source_age_verified(self) -> bool:
        return False


class PerceptionSource(Protocol):
    """Nonblocking cached-result interface, without executing an algorithm."""

    def latest_result(self) -> PerceptionResult | None: ...


@dataclass(frozen=True, slots=True)
class PerceptionAvailability:
    """Receipt/processing-age assessment, never navigation or flight permission."""

    result: PerceptionResult | None = None
    reason: str | None = None
    error: SensorError | None = None

    def __post_init__(self) -> None:
        if self.result is not None:
            if not isinstance(self.result, PerceptionResult):
                raise TypeError("Expected a PerceptionResult.")
            if self.result.status is not SensorStatus.AVAILABLE:
                raise ValueError("Non-available result data cannot be exposed.")
            if self.reason is not None or self.error is not None:
                raise ValueError("Available result cannot have rejection details.")
        elif self.reason is None:
            raise ValueError("Unavailable assessment requires a reason.")
        if self.reason is not None:
            _text(self.reason, "availability reason")
        if self.error is not None and not isinstance(self.error, SensorError):
            raise TypeError("Expected a SensorError.")

    @property
    def available(self) -> bool:
        return self.result is not None

    @property
    def source_age_verified(self) -> bool:
        return False


def perception_availability(
    result: PerceptionResult | None,
    *,
    now: float,
    max_receipt_age: float,
    max_result_age: float,
) -> PerceptionAvailability:
    """Check output age and every retained input; never choose a fallback source.

    max_receipt_age bounds each input's local receipt age; max_result_age bounds
    processing completion age. New processing/delivery cannot rejuvenate old
    inputs. Source-data age is never inferred from either. Re-evaluate each use.
    """
    _number(now, "current monotonic time", minimum=0)
    for name, value in (
        ("maximum receipt age", max_receipt_age),
        ("maximum result age", max_result_age),
    ):
        _number(value, name, minimum=0)
        if value == 0:
            raise ValueError(f"{name} must be positive.")
    if result is None:
        return PerceptionAvailability(reason="MISSING")
    if not isinstance(result, PerceptionResult):
        raise TypeError("Expected a PerceptionResult or None.")
    if result.status is not SensorStatus.AVAILABLE:
        return PerceptionAvailability(reason=result.status.name, error=result.error)
    completed_at = result.processing.completed_at
    if completed_at is None:
        return PerceptionAvailability(reason="MISSING_PROCESSING_TIME")
    if completed_at > now:
        return PerceptionAvailability(reason="FUTURE_RESULT")
    if result.received_at is not None and result.received_at > now:
        return PerceptionAvailability(reason="FUTURE_RECEIPT")
    if now - completed_at > max_result_age:
        return PerceptionAvailability(reason="STALE_RESULT")
    for observation in result.provenance:
        available = sensor_availability(
            observation, now=now, max_receipt_age=max_receipt_age
        )
        if not available.available:
            return PerceptionAvailability(
                reason=f"SOURCE_{available.reason}", error=available.error
            )
    return PerceptionAvailability(result=result)
