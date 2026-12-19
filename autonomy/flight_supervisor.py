"""Caller-driven flight observation and reporting, without control authority."""

import logging
import math
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum, auto
from threading import Lock, RLock
from typing import Protocol

from telemetry.flight_observation import FlightObservation
from telemetry.ownership import TelemetryBusyError

logger = logging.getLogger(__name__)


class ObservationSource(Protocol):
    def observe_flight(self, timeout: float = 1.0) -> FlightObservation: ...


class SafetyEvent(Enum):
    RECEIPT_HEALTHY = auto()
    HEARTBEAT_MISSING = auto()
    TELEMETRY_STALE = auto()
    TELEMETRY_TIMEOUT = auto()
    CONNECTION_LOST = auto()
    INVALID_TELEMETRY = auto()
    UNEXPECTED_MODE = auto()
    ARM_STATE_UNKNOWN = auto()
    UNEXPECTED_ARM_STATE = auto()
    OBSERVATION_BUSY = auto()
    OBSERVER_ERROR = auto()
    OBSERVATION_STOPPED = auto()


@dataclass(frozen=True)
class SafetyReport:
    observed_at: float
    observation: FlightObservation | None
    events: tuple[SafetyEvent, ...]
    operator_intervention_required: bool
    detail: str = ""


class FlightSupervisor:
    def __init__(
        self,
        source: ObservationSource,
        max_age: float = 3.0,
        expected_mode: str = "GUIDED",
        expected_armed: bool = True,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._validate_duration(max_age)
        if not isinstance(expected_mode, str) or not expected_mode.strip():
            raise ValueError("Expected mode must be a non-empty string.")
        if not isinstance(expected_armed, bool):
            raise TypeError("Expected ARM state must be a boolean.")
        self._source = source
        self._max_age = max_age
        self._expected_mode = expected_mode.strip().upper()
        self._expected_armed = expected_armed
        self._clock = clock if clock is not None else time.monotonic
        self._closed = False
        self._observing = Lock()
        self._reports_lock = RLock()
        self._last_report: SafetyReport | None = None

    @property
    def max_age(self) -> float:
        return self._max_age

    @property
    def closed(self) -> bool:
        with self._reports_lock:
            return self._closed

    @property
    def last_report(self) -> SafetyReport | None:
        with self._reports_lock:
            return self._last_report

    @staticmethod
    def _validate_duration(value: float) -> None:
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value <= 0
        ):
            raise ValueError("Observation duration must be a finite positive number.")

    def _publish(self, report: SafetyReport) -> SafetyReport:
        with self._reports_lock:
            return self._publish_locked(report)

    def _publish_locked(self, report: SafetyReport) -> SafetyReport:
        if self._closed and report.events != (SafetyEvent.OBSERVATION_STOPPED,):
            report = SafetyReport(
                self._clock(),
                None,
                (SafetyEvent.OBSERVATION_STOPPED,),
                True,
                "Observation is closed.",
            )
        previous = self._last_report
        self._last_report = report
        # Store one report and log changes only; repeated faults cannot grow a queue.
        if previous is None or (previous.events, previous.detail) != (
            report.events,
            report.detail,
        ):
            logger.log(
                logging.WARNING
                if report.operator_intervention_required
                else logging.INFO,
                "Flight safety observation changed.",
                extra={
                    "event": "flight_safety_observation",
                    "safety_events": [event.name for event in report.events],
                    "operator_required": report.operator_intervention_required,
                    "diagnostic": report.detail,
                },
            )
        return report

    def _unavailable(self, event: SafetyEvent, detail: str) -> SafetyReport:
        return self._publish(SafetyReport(self._clock(), None, (event,), True, detail))

    def observe(self, timeout: float = 1.0) -> SafetyReport:
        self._validate_duration(timeout)
        if self._closed:
            return self._unavailable(
                SafetyEvent.OBSERVATION_STOPPED, "Observation is closed."
            )
        if not self._observing.acquire(blocking=False):
            return self._unavailable(
                SafetyEvent.OBSERVATION_BUSY, "Observation is already in progress."
            )
        try:
            observation = self._source.observe_flight(timeout=timeout)
            if not isinstance(observation, FlightObservation):
                raise TypeError("Observation source returned an invalid snapshot.")
            return self._evaluate(observation)
        except TelemetryBusyError as error:
            return self._unavailable(SafetyEvent.OBSERVATION_BUSY, str(error))
        except TimeoutError as error:
            return self._unavailable(SafetyEvent.TELEMETRY_TIMEOUT, str(error))
        except (ConnectionError, OSError) as error:
            return self._unavailable(SafetyEvent.CONNECTION_LOST, str(error))
        except KeyboardInterrupt:
            self._unavailable(
                SafetyEvent.OBSERVER_ERROR,
                "Observation interrupted: KeyboardInterrupt.",
            )
            raise
        except Exception as error:
            detail = f"{type(error).__name__}: {error}"
            previous = self.last_report
            if (
                previous is None
                or previous.events != (SafetyEvent.OBSERVER_ERROR,)
                or previous.detail != detail
            ):
                logger.exception(
                    "Flight observer failed.", extra={"event": "flight_observer_error"}
                )
            return self._unavailable(SafetyEvent.OBSERVER_ERROR, detail)
        finally:
            self._observing.release()

    def _evaluate(self, observation: FlightObservation) -> SafetyReport:
        now = self._clock()
        events: list[SafetyEvent] = []
        times = (observation.heartbeat_received_at, observation.position_received_at)
        invalid_times = any(
            received is not None
            and (
                isinstance(received, bool)
                or not isinstance(received, (int, float))
                or not math.isfinite(received)
            )
            for received in times
        )
        if observation.heartbeat_received_at is None:
            events.append(SafetyEvent.HEARTBEAT_MISSING)
        if invalid_times or any(
            received is None or not 0 <= now - received <= self._max_age
            for received in times
        ):
            events.append(SafetyEvent.TELEMETRY_STALE)
        altitude = observation.relative_altitude
        invalid_position = observation.position_received_at is not None and (
            isinstance(altitude, bool)
            or not isinstance(altitude, (int, float))
            or not math.isfinite(altitude)
        )
        if observation.invalid_messages or invalid_times or invalid_position:
            events.append(SafetyEvent.INVALID_TELEMETRY)
        if observation.flight_mode != self._expected_mode:
            events.append(SafetyEvent.UNEXPECTED_MODE)
        if observation.armed is not True and observation.armed is not False:
            events.append(SafetyEvent.ARM_STATE_UNKNOWN)
        elif observation.armed is not self._expected_armed:
            events.append(SafetyEvent.UNEXPECTED_ARM_STATE)
        if not events:
            events.append(SafetyEvent.RECEIPT_HEALTHY)
        return self._publish(
            SafetyReport(
                now,
                observation,
                tuple(events),
                events != [SafetyEvent.RECEIPT_HEALTHY],
            )
        )

    def close(self) -> SafetyReport:
        """Stop observation only; the borrowed transport and vehicle are untouched."""
        with self._reports_lock:
            self._closed = True
            return self._unavailable(
                SafetyEvent.OBSERVATION_STOPPED, "Observation is closed."
            )
