"""Immutable scalar observations, with local receipt age distinct from source age.

These values provide no navigation validity, flight authority or source-clock
verification. Producers own decoding; consumers choose their receipt age budget.
"""

from dataclasses import dataclass
from enum import Enum, auto
from typing import Protocol

from numeric_validation import is_finite_number


def _text(value: str, name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{name} must be text.")
    if not value.strip():
        raise ValueError(f"{name} must not be empty.")


def _number(value: float, name: str, *, minimum: float | None = None) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a number.")
    if not is_finite_number(value) or (minimum is not None and value < minimum):
        raise ValueError(f"{name} must be finite and within its declared range.")


@dataclass(frozen=True, slots=True)
class SensorIdentity:
    """Producer-declared identifiers, not hardware discovery or authentication."""

    sensor_id: str
    sensor_type: str
    source_id: str

    def __post_init__(self) -> None:
        for name in ("sensor_id", "sensor_type", "source_id"):
            _text(getattr(self, name), name)


@dataclass(frozen=True, slots=True)
class SensorMeasurement:
    """One finite scalar; quantity name and unit are supplied by the producer.

    No unit conversion, sensor-specific range or confidence policy is implied.
    Images, vectors and detection models need separately specified contracts.
    """

    name: str
    value: float
    unit: str

    def __post_init__(self) -> None:
        _text(self.name, "measurement name")
        _text(self.unit, "measurement unit")
        _number(self.value, "measurement value")


@dataclass(frozen=True, slots=True)
class SensorError:
    """Producer diagnostic; exclude secrets/raw exceptions from messages."""

    code: str
    message: str

    def __post_init__(self) -> None:
        _text(self.code, "error code")
        _text(self.message, "error message")


class SensorStatus(Enum):
    """Data-exchange status, not a mission or safety state machine."""

    AVAILABLE = auto()
    MISSING = auto()
    INVALID = auto()
    UNAVAILABLE = auto()
    ERROR = auto()


def _validate_measurements(measurements: tuple[SensorMeasurement, ...]) -> None:
    """Share scalar payload invariants with derived perception results."""
    if not isinstance(measurements, tuple) or any(
        not isinstance(item, SensorMeasurement) for item in measurements
    ):
        raise TypeError("Measurements must be a tuple of SensorMeasurement.")
    if len({item.name for item in measurements}) != len(measurements):
        raise ValueError("Measurement names must be unique within an observation.")


def _validate_payload(
    status: SensorStatus,
    measurements: tuple[SensorMeasurement, ...],
    error: SensorError | None,
) -> None:
    """Share data-state rules without creating a mission/safety state machine."""
    if error is not None and not isinstance(error, SensorError):
        raise TypeError("Observation error must be a SensorError.")
    if status is SensorStatus.AVAILABLE:
        if not measurements or error is not None:
            raise ValueError("Available observations need measurements and no error.")
    elif measurements:
        raise ValueError("Non-available observations must not expose measurements.")
    if status in (SensorStatus.INVALID, SensorStatus.ERROR) and error is None:
        raise ValueError("Invalid/error observations require a diagnostic.")


@dataclass(frozen=True, slots=True)
class SensorObservation:
    """Local monotonic receipt seconds plus optional unverified source seconds.

    received_at must be sampled at transport receipt by the producer, never
    refreshed on cache reads. Non-available records may omit receipt time instead
    of fabricating a received sample. measured_at uses measurement_clock's origin;
    clocks are not compared or synchronized here. All known times are nonnegative.
    """

    identity: SensorIdentity
    received_at: float | None
    status: SensorStatus
    measurements: tuple[SensorMeasurement, ...] = ()
    measured_at: float | None = None
    measurement_clock: str | None = None
    message_id: str | None = None
    error: SensorError | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.identity, SensorIdentity):
            raise TypeError("Observation requires a SensorIdentity.")
        if not isinstance(self.status, SensorStatus):
            raise TypeError("Observation requires a SensorStatus.")
        if self.received_at is None:
            if self.status is SensorStatus.AVAILABLE:
                raise ValueError("Available observations require a receipt timestamp.")
        else:
            _number(self.received_at, "receipt time", minimum=0)
        _validate_measurements(self.measurements)
        if (self.measured_at is None) != (self.measurement_clock is None):
            raise ValueError("Measurement time and clock must be supplied together.")
        if self.measured_at is not None:
            _number(self.measured_at, "measurement time", minimum=0)
        if self.measurement_clock is not None:
            _text(self.measurement_clock, "measurement clock")
        if self.message_id is not None:
            _text(self.message_id, "message identity")
        _validate_payload(self.status, self.measurements, self.error)

    @property
    def source_age_verified(self) -> bool:
        """A timestamp/clock label alone cannot establish source-data age."""
        return False


class SensorSource(Protocol):
    """Cached, nonblocking snapshot provider, implemented by a future adapter.

    No I/O, acquisition loop, scheduling or ownership is implemented here.
    Unexpected adapter exceptions must propagate; they are not healthy readings.
    """

    def latest_observation(self) -> SensorObservation | None: ...


@dataclass(frozen=True, slots=True)
class SensorAvailability:
    """Instantaneous receipt-only assessment; re-evaluate before each use.

    An available result is still source-unverified and never flight permission.
    Rejected observations are not exposed; their diagnostic may be retained.
    """

    observation: SensorObservation | None = None
    reason: str | None = None
    error: SensorError | None = None

    def __post_init__(self) -> None:
        if self.observation is not None:
            if not isinstance(self.observation, SensorObservation):
                raise TypeError("Availability requires a SensorObservation.")
            if self.observation.status is not SensorStatus.AVAILABLE:
                raise ValueError("Only available observation data may be exposed.")
            if self.reason is not None or self.error is not None:
                raise ValueError(
                    "Available data cannot coexist with rejection details."
                )
        elif self.reason is None:
            raise ValueError("Unavailable results require a reason.")
        if self.reason is not None:
            _text(self.reason, "availability reason")
        if self.error is not None and not isinstance(self.error, SensorError):
            raise TypeError("Availability error must be a SensorError.")

    @property
    def available(self) -> bool:
        return self.observation is not None

    @property
    def source_age_verified(self) -> bool:
        return False


def sensor_availability(
    observation: SensorObservation | None,
    *,
    now: float,
    max_receipt_age: float,
) -> SensorAvailability:
    """Assess existing data only; no clock sampling, producer call or transport I/O.

    now shares the producer's monotonic receipt clock. The caller supplies a
    finite, positive age budget; equality at the budget is accepted. Unknown
    source age remains unknown even when local receipt is current.
    """
    _number(now, "current monotonic time", minimum=0)
    _number(max_receipt_age, "maximum receipt age", minimum=0)
    if max_receipt_age == 0:
        raise ValueError("Maximum receipt age must be positive.")
    if observation is None:
        return SensorAvailability(reason="MISSING")
    if not isinstance(observation, SensorObservation):
        raise TypeError("Expected a SensorObservation or None.")
    if observation.status is not SensorStatus.AVAILABLE:
        return SensorAvailability(
            reason=observation.status.name, error=observation.error
        )
    received_at = observation.received_at
    if received_at is None:
        return SensorAvailability(reason="MISSING_RECEIPT")
    age = now - received_at
    if age < 0:
        return SensorAvailability(reason="FUTURE_RECEIPT")
    if age > max_receipt_age:
        return SensorAvailability(reason="STALE")
    return SensorAvailability(observation=observation)
