"""Explicit producer/consumer contracts over the existing passive data models.

All definitions are caller supplied, never discovered or inferred. Matching
metadata establishes compatibility only, not calibration, clock synchronization,
authenticated provenance or flight authority. Original payloads are not changed.
"""

from dataclasses import dataclass
from typing import TypedDict

from landing_interfaces.contracts import (
    DockReport,
    InterfaceAvailability,
    LandingTargetReport,
    dock_availability,
    landing_target_availability,
)
from sensors.contracts import (
    SensorIdentity,
    SensorMeasurement,
    SensorObservation,
    SensorStatus,
    _text,
)


@dataclass(frozen=True, slots=True)
class ClockDomain:
    """Declared clock origin/session. Numeric timestamps remain seconds.

    Receipt/processing clocks must be local monotonic clocks. Source clocks may
    be unrelated and unverified. epoch_id distinguishes resets/restarts; a label
    alone cannot prove that a producer actually used this clock.
    """

    domain_id: str
    epoch_id: str
    unit: str = "s"

    def __post_init__(self) -> None:
        _text(self.domain_id, "clock domain")
        _text(self.epoch_id, "clock epoch")
        _text(self.unit, "clock unit")
        if self.unit != "s":
            raise ValueError("Timestamp units must be seconds; no conversion exists.")


@dataclass(frozen=True, slots=True)
class ReferenceFrame:
    """Producer-agreed frame definition/version, origin and ordered axis labels.

    definition_id must reference an agreed specification of directions/convention.
    No NED/ENU/body axes, dimensionality, handedness or transforms are assumed.
    """

    frame_id: str
    definition_id: str
    origin_id: str
    axes: tuple[str, ...]

    def __post_init__(self) -> None:
        for name in ("frame_id", "definition_id", "origin_id"):
            _text(getattr(self, name), name)
        if not isinstance(self.axes, tuple):
            raise TypeError("Frame axes must be an immutable tuple.")
        for axis in self.axes:
            _text(axis, "axis label")
        if not self.axes or len(set(self.axes)) != len(self.axes):
            raise ValueError("Frame axis labels must be nonempty and unique.")


@dataclass(frozen=True, slots=True)
class MeasurementSpec:
    """Exact quantity-name/unit tokens; aliases or conversions are not accepted."""

    name: str
    unit: str

    def __post_init__(self) -> None:
        _text(self.name, "measurement name")
        _text(self.unit, "measurement unit")


def _specs(values: tuple[MeasurementSpec, ...]) -> None:
    if not isinstance(values, tuple) or any(
        not isinstance(value, MeasurementSpec) for value in values
    ):
        raise TypeError("Measurement schema must be a tuple of MeasurementSpec.")
    if not values or len({value.name for value in values}) != len(values):
        raise ValueError("Measurement names must be nonempty and unique.")


@dataclass(frozen=True, slots=True)
class ObservationContract:
    """A source's identity, units, receipt clock and optional source-time/frame.

    measurement_clock=None explicitly means AVAILABLE data has no source time.
    A supplied source-clock domain must match SensorObservation.measurement_clock;
    its epoch is declared out of band and never inferred from a raw timestamp.
    frame=None explicitly declares unframed scalar data, suitable for dock data.
    """

    identity: SensorIdentity
    receipt_clock: ClockDomain
    measurements: tuple[MeasurementSpec, ...]
    measurement_clock: ClockDomain | None = None
    frame: ReferenceFrame | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.identity, SensorIdentity):
            raise TypeError("Observation contract requires SensorIdentity.")
        if not isinstance(self.receipt_clock, ClockDomain):
            raise TypeError("Receipt clock must be a ClockDomain.")
        _specs(self.measurements)
        if self.measurement_clock is not None and not isinstance(
            self.measurement_clock, ClockDomain
        ):
            raise TypeError("Source clock must be a ClockDomain or None.")
        if self.frame is not None and not isinstance(self.frame, ReferenceFrame):
            raise TypeError("Frame must be a ReferenceFrame or None.")


@dataclass(frozen=True, slots=True)
class ResultContract:
    """Output frame/units and complete independent input contracts.

    All local input receipt, processing and result-delivery times share exactly
    this receipt clock. Distinct source measurement clocks are not synchronized.
    """

    frame: ReferenceFrame
    receipt_clock: ClockDomain
    measurements: tuple[MeasurementSpec, ...]
    sources: tuple[ObservationContract, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.frame, ReferenceFrame):
            raise TypeError("Result frame must be a ReferenceFrame.")
        if not isinstance(self.receipt_clock, ClockDomain):
            raise TypeError("Receipt clock must be a ClockDomain.")
        _specs(self.measurements)
        if not isinstance(self.sources, tuple) or any(
            not isinstance(source, ObservationContract) for source in self.sources
        ):
            raise TypeError("Sources must be a tuple of ObservationContract.")
        keys = {
            (source.identity.source_id, source.identity.sensor_id)
            for source in self.sources
        }
        if not keys or len(keys) != len(self.sources):
            raise ValueError("Source contracts must be nonempty and unique.")
        if any(source.receipt_clock != self.receipt_clock for source in self.sources):
            raise ValueError("All local timestamps must share one receipt clock.")


@dataclass(frozen=True, slots=True)
class DeclaredTarget:
    """Bind explicit producer metadata to an unchanged report; no inference."""

    report: LandingTargetReport
    contract: ResultContract

    def __post_init__(self) -> None:
        if not isinstance(self.report, LandingTargetReport) or not isinstance(
            self.contract, ResultContract
        ):
            raise TypeError("Expected a target report and ResultContract.")
        if self.report.frame_id != self.contract.frame.frame_id:
            raise ValueError("Report frame label must match its declared frame.")


@dataclass(frozen=True, slots=True)
class DeclaredDock:
    """Bind a producer observation contract without assigning dock semantics."""

    report: DockReport
    contract: ObservationContract

    def __post_init__(self) -> None:
        if not isinstance(self.report, DockReport) or not isinstance(
            self.contract, ObservationContract
        ):
            raise TypeError("Expected a dock report and ObservationContract.")


class _TargetOptions(TypedDict):
    expected_target_id: str
    expected_frame_id: str
    expected_processor_id: str
    expected_sources: tuple[SensorIdentity, ...]
    now: float
    max_receipt_age: float
    max_result_age: float
    cancelled: bool
    shutdown: bool


class _DockOptions(TypedDict):
    enabled: bool
    expected_dock_id: str | None
    expected_identity: SensorIdentity | None
    now: float
    max_receipt_age: float
    cancelled: bool
    shutdown: bool


def _units(
    actual: tuple[MeasurementSpec, ...] | tuple[SensorMeasurement, ...],
    expected: tuple[MeasurementSpec, ...],
) -> str | None:
    left = {item.name: item.unit for item in actual}
    right = {item.name: item.unit for item in expected}
    if left.keys() != right.keys():
        return "MEASUREMENT_SCHEMA_MISMATCH"
    return "UNIT_MISMATCH" if left != right else None


def _observation_contract(
    actual: ObservationContract, expected: ObservationContract
) -> str | None:
    for left, right, reason in (
        (actual.identity, expected.identity, "SOURCE_MISMATCH"),
        (actual.frame, expected.frame, "FRAME_MISMATCH"),
        (actual.receipt_clock, expected.receipt_clock, "RECEIPT_CLOCK_MISMATCH"),
        (
            actual.measurement_clock,
            expected.measurement_clock,
            "MEASUREMENT_CLOCK_MISMATCH",
        ),
    ):
        if left != right:
            return reason
    return _units(actual.measurements, expected.measurements)


def _observation(
    observation: SensorObservation, contract: ObservationContract, now: float
) -> str | None:
    if observation.identity != contract.identity:
        return "SOURCE_MISMATCH"
    if observation.received_at is not None and observation.received_at > now:
        return "FUTURE_RECEIPT"
    expected_clock = contract.measurement_clock
    # Absent timestamps are legitimate on unavailable/error records, not invented.
    if (
        observation.status is SensorStatus.AVAILABLE
        or observation.measured_at is not None
    ):
        label = expected_clock.domain_id if expected_clock is not None else None
        if observation.measurement_clock != label:
            return "MEASUREMENT_CLOCK_MISMATCH"
    if observation.status is SensorStatus.AVAILABLE:
        return _units(observation.measurements, contract.measurements)
    return None


def target_data_availability(
    value: DeclaredTarget | None,
    *,
    expected: ResultContract,
    now_clock: ClockDomain,
    expected_target_id: str,
    expected_processor_id: str,
    now: float,
    max_receipt_age: float,
    max_result_age: float,
    cancelled: bool = False,
    shutdown: bool = False,
) -> InterfaceAvailability:
    """Strict compatibility assessment; compare clock identities before any ages.

    Missing source times stay unknown. Every AVAILABLE output/input name and unit
    must match its declared and expected schema exactly (tuple order is irrelevant).
    """
    if not isinstance(expected, ResultContract) or not isinstance(
        now_clock, ClockDomain
    ):
        raise TypeError("Expected ResultContract and current ClockDomain.")
    if value is not None and not isinstance(value, DeclaredTarget):
        raise TypeError("Expected a DeclaredTarget or None.")
    options: _TargetOptions = {
        "expected_target_id": expected_target_id,
        "expected_frame_id": expected.frame.frame_id,
        "expected_processor_id": expected_processor_id,
        "expected_sources": tuple(source.identity for source in expected.sources),
        "now": now,
        "max_receipt_age": max_receipt_age,
        "max_result_age": max_result_age,
        "cancelled": cancelled,
        "shutdown": shutdown,
    }
    # Reuse legacy config/lifecycle validation with no payload/time arithmetic.
    unavailable = landing_target_availability(None, **options)
    if value is None or cancelled or shutdown:
        return unavailable
    actual = value.contract
    if actual.frame != expected.frame:
        return InterfaceAvailability(reason="FRAME_MISMATCH")
    if (
        actual.receipt_clock != expected.receipt_clock
        or now_clock != expected.receipt_clock
    ):
        return InterfaceAvailability(reason="RECEIPT_CLOCK_MISMATCH")
    reason = _units(actual.measurements, expected.measurements)
    if reason is not None:
        return InterfaceAvailability(reason=reason)
    declared = {source.identity: source for source in actual.sources}
    required = {source.identity: source for source in expected.sources}
    if declared.keys() != required.keys():
        return InterfaceAvailability(reason="SOURCE_MISMATCH")
    for identity, source in declared.items():
        reason = _observation_contract(source, required[identity])
        if reason is not None:
            return InterfaceAvailability(reason=f"SOURCE_{reason}")
    result = value.report.result
    if result.processing.started_at is not None and result.processing.started_at > now:
        return InterfaceAvailability(reason="FUTURE_PROCESSING")
    if (
        result.processing.completed_at is not None
        and result.processing.completed_at > now
    ):
        return InterfaceAvailability(reason="FUTURE_RESULT")
    if result.received_at is not None and result.received_at > now:
        return InterfaceAvailability(reason="FUTURE_RECEIPT")
    for observation in result.provenance:
        input_contract = declared.get(observation.identity)
        if input_contract is None:
            return InterfaceAvailability(reason="SOURCE_MISMATCH")
        reason = _observation(observation, input_contract, now)
        if reason is not None:
            return InterfaceAvailability(reason=f"SOURCE_{reason}")
    if result.status is SensorStatus.AVAILABLE:
        reason = _units(result.measurements, expected.measurements)
        if reason is not None:
            return InterfaceAvailability(reason=reason)
    return landing_target_availability(value.report, **options)


def dock_data_availability(
    value: DeclaredDock | None,
    *,
    now_clock: ClockDomain,
    now: float,
    max_receipt_age: float,
    enabled: bool = False,
    expected: ObservationContract | None = None,
    expected_dock_id: str | None = None,
    cancelled: bool = False,
    shutdown: bool = False,
) -> InterfaceAvailability:
    """Strict optional dock data adapter, disabled by default; no dock protocol."""
    if not isinstance(now_clock, ClockDomain):
        raise TypeError("Current clock must be a ClockDomain.")
    if expected is not None and not isinstance(expected, ObservationContract):
        raise TypeError("Expected an ObservationContract or None.")
    if value is not None and not isinstance(value, DeclaredDock):
        raise TypeError("Expected a DeclaredDock or None.")
    options: _DockOptions = {
        "enabled": enabled,
        "expected_dock_id": expected_dock_id,
        "expected_identity": expected.identity if expected is not None else None,
        "now": now,
        "max_receipt_age": max_receipt_age,
        "cancelled": cancelled,
        "shutdown": shutdown,
    }
    unavailable = dock_availability(None, **options)
    if value is None or not enabled or cancelled or shutdown:
        return unavailable
    if expected is None:
        raise ValueError("Enabled dock requires an expected contract.")
    reason = _observation_contract(value.contract, expected)
    if reason is not None:
        return InterfaceAvailability(reason=reason)
    if now_clock != expected.receipt_clock:
        return InterfaceAvailability(reason="RECEIPT_CLOCK_MISMATCH")
    reason = _observation(value.report.observation, expected, now)
    if reason is not None:
        return InterfaceAvailability(reason=reason)
    return dock_availability(value.report, **options)
