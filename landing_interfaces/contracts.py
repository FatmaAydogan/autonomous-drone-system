"""Passive precision-landing and optional dock integration envelopes.

Producer-declared labels are not authenticated identities, geometric validation,
landing permission or evidence of physical docking. No provider is called here.
All receipt/processing times must share the caller's monotonic clock origin.
"""

from dataclasses import dataclass
from typing import Protocol

from perception.contracts import PerceptionResult, perception_availability
from sensors.contracts import (
    SensorError,
    SensorIdentity,
    SensorObservation,
    SensorStatus,
    _number,
    _text,
    sensor_availability,
)


@dataclass(frozen=True, slots=True)
class LandingTargetReport:
    """Label an existing result without decoding or transforming its measurements.

    target_id and frame_id must be agreed with the sensing producer. A matching
    frame label does not verify axes, units, calibration or coordinate transforms.
    The retained PerceptionResult owns result identity, timing and provenance.
    """

    target_id: str
    frame_id: str
    result: PerceptionResult

    def __post_init__(self) -> None:
        _text(self.target_id, "target identity")
        _text(self.frame_id, "reference frame identity")
        if not isinstance(self.result, PerceptionResult):
            raise TypeError("Target report requires a PerceptionResult.")


class LandingTargetSource(Protocol):
    """Future cached, nonblocking report provider; never a command interface."""

    def latest_target(self) -> LandingTargetReport | None: ...


@dataclass(frozen=True, slots=True)
class DockReport:
    """Preserve an existing observation under a producer-declared dock identity.

    Scalar payload semantics remain producer-owned. AVAILABLE means data exists;
    it never means the dock is clear, contacted, latched, charging or safe.
    """

    dock_id: str
    observation: SensorObservation

    def __post_init__(self) -> None:
        _text(self.dock_id, "dock identity")
        if not isinstance(self.observation, SensorObservation):
            raise TypeError("Dock report requires a SensorObservation.")


class DockSource(Protocol):
    """Future cached dock data provider; no discovery, transport or actuation."""

    def latest_dock(self) -> DockReport | None: ...


@dataclass(frozen=True, slots=True)
class InterfaceAvailability:
    """Instantaneous data-only assessment; never retain as flight permission.

    Use the assessment functions to check age, expectations and local lifecycle.
    Direct construction validates consistency only, as in Step 11 contracts.
    """

    report: LandingTargetReport | DockReport | None = None
    reason: str | None = None
    error: SensorError | None = None

    def __post_init__(self) -> None:
        if self.report is not None:
            if isinstance(self.report, LandingTargetReport):
                status = self.report.result.status
            elif isinstance(self.report, DockReport):
                status = self.report.observation.status
            else:
                raise TypeError("Expected a landing target or dock report.")
            if status is not SensorStatus.AVAILABLE:
                raise ValueError("Non-available payload cannot be exposed.")
            if self.reason is not None or self.error is not None:
                raise ValueError("Available data cannot have rejection details.")
        elif self.reason is None:
            raise ValueError("Rejected data requires a reason.")
        if self.reason is not None:
            _text(self.reason, "availability reason")
        if self.error is not None and not isinstance(self.error, SensorError):
            raise TypeError("Expected a SensorError.")

    @property
    def available(self) -> bool:
        return self.report is not None

    @property
    def source_age_verified(self) -> bool:
        return False


def _context(
    now: float, max_receipt_age: float, cancelled: bool, shutdown: bool
) -> str | None:
    _number(now, "current monotonic time", minimum=0)
    _number(max_receipt_age, "maximum receipt age", minimum=0)
    if max_receipt_age == 0:
        raise ValueError("Maximum receipt age must be positive.")
    if not isinstance(cancelled, bool) or not isinstance(shutdown, bool):
        raise TypeError("Lifecycle flags must be booleans.")
    if shutdown:
        return "SHUTDOWN"
    if cancelled:
        return "CANCELLED"
    return None


def landing_target_availability(
    report: LandingTargetReport | None,
    *,
    expected_target_id: str,
    expected_frame_id: str,
    expected_processor_id: str,
    expected_sources: tuple[SensorIdentity, ...],
    now: float,
    max_receipt_age: float,
    max_result_age: float,
    cancelled: bool = False,
    shutdown: bool = False,
) -> InterfaceAvailability:
    """Check exact declared provenance and age without selecting a target.

    expected_sources must enumerate the entire agreed provenance, in any order.
    Keys use (source_id, sensor_id); sensor_type must also match. No fallback,
    source-clock synchronization, geometric conversion or safety policy exists.
    Lifecycle flags are explicit caller snapshots, not MissionCoordinator hooks.
    """
    reason = _context(now, max_receipt_age, cancelled, shutdown)
    _number(max_result_age, "maximum result age", minimum=0)
    if max_result_age == 0:
        raise ValueError("Maximum result age must be positive.")
    for name, value in (
        ("expected target identity", expected_target_id),
        ("expected frame identity", expected_frame_id),
        ("expected processor identity", expected_processor_id),
    ):
        _text(value, name)
    if not isinstance(expected_sources, tuple) or any(
        not isinstance(identity, SensorIdentity) for identity in expected_sources
    ):
        raise TypeError("Expected sources must be a tuple of SensorIdentity.")
    keys = {(identity.source_id, identity.sensor_id) for identity in expected_sources}
    if not keys or len(keys) != len(expected_sources):
        raise ValueError("Expected sources must be nonempty and unique.")
    if report is not None and not isinstance(report, LandingTargetReport):
        raise TypeError("Expected a LandingTargetReport or None.")
    if reason is not None:
        return InterfaceAvailability(reason=reason)
    if report is None:
        return InterfaceAvailability(reason="MISSING_TARGET")
    if report.target_id != expected_target_id:
        return InterfaceAvailability(reason="TARGET_MISMATCH")
    if report.frame_id != expected_frame_id:
        return InterfaceAvailability(reason="FRAME_MISMATCH")
    result = report.result
    if result.processing.processor_id != expected_processor_id:
        return InterfaceAvailability(reason="PROCESSOR_MISMATCH")
    # Error/missing reports often have no provenance. Preserve their diagnostic.
    if result.status is SensorStatus.AVAILABLE and {
        item.identity for item in result.provenance
    } != set(expected_sources):
        return InterfaceAvailability(reason="SOURCE_MISMATCH")
    assessment = perception_availability(
        result,
        now=now,
        max_receipt_age=max_receipt_age,
        max_result_age=max_result_age,
    )
    if not assessment.available:
        return InterfaceAvailability(reason=assessment.reason, error=assessment.error)
    return InterfaceAvailability(report=report)


def dock_availability(
    report: DockReport | None,
    *,
    enabled: bool = False,
    expected_dock_id: str | None = None,
    expected_identity: SensorIdentity | None = None,
    now: float,
    max_receipt_age: float,
    cancelled: bool = False,
    shutdown: bool = False,
) -> InterfaceAvailability:
    """Assess optional dock data; disabled by default and never required to land.

    Enabling only permits data assessment, not dock actuation or flight. A missing
    dock does not alter target availability, mission state or recovery policy.
    """
    reason = _context(now, max_receipt_age, cancelled, shutdown)
    if not isinstance(enabled, bool):
        raise TypeError("Dock enabled flag must be boolean.")
    if report is not None and not isinstance(report, DockReport):
        raise TypeError("Expected a DockReport or None.")
    if expected_dock_id is not None:
        _text(expected_dock_id, "expected dock identity")
    if expected_identity is not None and not isinstance(
        expected_identity, SensorIdentity
    ):
        raise TypeError("Expected identity must be a SensorIdentity.")
    if enabled and (expected_dock_id is None or expected_identity is None):
        raise ValueError("Enabled dock requires explicit expected identities.")
    if reason is not None:
        return InterfaceAvailability(reason=reason)
    if not enabled:
        return InterfaceAvailability(reason="DOCK_DISABLED")
    if report is None:
        return InterfaceAvailability(reason="MISSING_DOCK")
    if report.dock_id != expected_dock_id:
        return InterfaceAvailability(reason="DOCK_MISMATCH")
    if report.observation.identity != expected_identity:
        return InterfaceAvailability(reason="SOURCE_MISMATCH")
    assessment = sensor_availability(
        report.observation, now=now, max_receipt_age=max_receipt_age
    )
    if not assessment.available:
        return InterfaceAvailability(reason=assessment.reason, error=assessment.error)
    return InterfaceAvailability(report=report)
