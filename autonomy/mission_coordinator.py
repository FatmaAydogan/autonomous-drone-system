import logging
import math
import time
from dataclasses import dataclass, field
from enum import Enum, auto
from threading import Event, Lock
from typing import Protocol

from autonomy.flight_supervisor import FlightSupervisor, SafetyEvent, SafetyReport
from autonomy.mission_manager import MissionManager, MissionState
from telemetry.flight_observation import FlightObservation

logger = logging.getLogger(__name__)


class MissionCancellationRequested(RuntimeError):
    """Startup stopped before an ARM attempt; vehicle safety is not implied."""


class MissionPolicyRequired(RuntimeError):
    """Operator authority is required; no new flight-control policy is assumed."""


@dataclass(frozen=True)
class RecoveryReport:
    attempt: int
    landing_confirmed: bool
    diagnostic: str
    interrupted: bool = False


@dataclass(frozen=True)
class MonitoringConfig:
    observation_interval: float
    observation_timeout: float
    max_schedule_lateness: float
    max_report_age: float

    def __post_init__(self) -> None:
        for name in (
            "observation_interval",
            "observation_timeout",
            "max_schedule_lateness",
            "max_report_age",
        ):
            value = getattr(self, name)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or value < 0
                or (name != "max_schedule_lateness" and value == 0)
            ):
                raise ValueError(
                    f"{name} must be finite and {'non-negative' if name == 'max_schedule_lateness' else 'positive'}."
                )
        if self.observation_timeout >= self.observation_interval:
            raise ValueError("Observation timeout must be less than the interval.")
        if self.required_freshness > self.max_report_age:
            raise ValueError(
                "Report freshness must cover interval, lateness and timeout."
            )

    @property
    def required_freshness(self) -> float:
        return (
            self.observation_interval
            + self.max_schedule_lateness
            + self.observation_timeout
        )


class MonitoringIssue(Enum):
    NOT_STARTED = auto()
    AWAITING_OBSERVATION = auto()
    STOPPED = auto()
    SHUTDOWN = auto()
    BUSY = auto()
    OVERDUE = auto()
    TIMEOUT = auto()
    EXPIRED = auto()
    OBSERVATION_FAILED = auto()
    INTERRUPTED = auto()
    INVALID_REPORT = auto()
    RECOVERY_FAILED = auto()


@dataclass(frozen=True)
class MonitoringIncident:
    incident_id: int
    occurred_at: float
    issue: MonitoringIssue
    detail: str
    report: SafetyReport | None


@dataclass(frozen=True)
class MonitoringAcknowledgment:
    incident_id: int
    acknowledged_at: float
    note: str
    incidents: tuple[MonitoringIncident, ...]


@dataclass(frozen=True)
class MonitoringStatus:
    enabled: bool
    in_progress: bool
    next_due_at: float | None
    last_report: SafetyReport | None
    valid_until: float | None
    receipt_current: bool
    operator_intervention_required: bool
    issue: MonitoringIssue | None
    intervention_pending: bool
    first_incident: MonitoringIncident | None
    latest_incident: MonitoringIncident | None
    pending_issues: frozenset[MonitoringIssue]
    pending_safety_events: frozenset[SafetyEvent]
    pending_incidents: tuple[MonitoringIncident, ...]
    last_acknowledgment: MonitoringAcknowledgment | None
    shutdown_requested: bool = False
    cancellation_requested: bool = False


@dataclass
class _MonitoringSession:
    config: MonitoringConfig | None = None
    enabled: bool = False
    in_progress: bool = False
    generation: int = 0
    epoch: float = 0.0
    next_due_at: float | None = None
    last_report: SafetyReport | None = None
    valid_until: float | None = None
    issue: MonitoringIssue | None = MonitoringIssue.NOT_STARTED
    intervention_pending: bool = False
    incident_sequence: int = 0
    first_incident: MonitoringIncident | None = None
    latest_incident: MonitoringIncident | None = None
    pending_issues: set[MonitoringIssue] = field(default_factory=set)
    pending_safety_events: set[SafetyEvent] = field(default_factory=set)
    pending_conditions: dict[MonitoringIssue | SafetyEvent, MonitoringIncident] = field(
        default_factory=dict
    )
    last_acknowledgment: MonitoringAcknowledgment | None = None
    reported_recovery_attempt: int = 0


class PreflightController(Protocol):
    def connect(self) -> object: ...

    def verify_sitl(self) -> object: ...

    def check_preflight_state(self) -> object: ...

    def is_armed(self, timeout: float = 5.0) -> bool: ...

    def set_flight_mode(
        self,
        mode: str,
        timeout: float = 10.0,
    ) -> bool: ...

    def get_flight_mode(self, timeout: float = 5.0) -> str: ...

    def arm(self) -> bool: ...

    def takeoff(self, altitude: float) -> bool: ...

    def wait_until_altitude(
        self,
        target_altitude: float,
        timeout: float = 30.0,
    ) -> bool: ...

    def recover_landing(
        self,
        timeout: float = 60.0,
    ) -> bool: ...


class MissionCoordinator:
    def __init__(
        self,
        manager: MissionManager,
        controller: PreflightController,
        supervisor: FlightSupervisor | None = None,
    ) -> None:
        self._manager = manager
        self._controller = controller
        self._supervisor = supervisor
        self._operation_lock = Lock()
        self._lifecycle_lock = Lock()
        self._recovery_lock = Lock()
        self._stop_requested = Event()
        self._arm_attempted = False
        self._takeoff_attempted = False
        self._recovery_in_progress = False
        self._last_recovery: RecoveryReport | None = None
        self._recovery_attempts = 0
        self._closed = False
        self._monitoring = _MonitoringSession()

    @property
    def last_recovery(self) -> RecoveryReport | None:
        return self._last_recovery

    @property
    def cancellation_requested(self) -> bool:
        return self._stop_requested.is_set()

    @property
    def recovery_in_progress(self) -> bool:
        return self._recovery_in_progress

    def observe_safety(self, timeout: float = 1.0) -> SafetyReport:
        if self._supervisor is None:
            raise RuntimeError("No flight supervisor is attached.")
        if not self._operation_lock.acquire(blocking=False):
            raise RuntimeError("A mission operation is already in progress.")
        try:
            with self._lifecycle_lock:
                if self._monitoring.enabled:
                    self._monitoring_fault(
                        time.monotonic(),
                        MonitoringIssue.BUSY,
                        "Use monitoring_tick while periodic monitoring is enabled.",
                    )
                    raise RuntimeError(
                        "Use monitoring_tick while periodic monitoring is enabled."
                    )
            return self._supervisor.observe(timeout)
        finally:
            self._operation_lock.release()

    def start_monitoring(self, config: MonitoringConfig) -> MonitoringStatus:
        """Enable caller-driven observation only; never start or resume a mission."""
        if not isinstance(config, MonitoringConfig):
            raise TypeError("A MonitoringConfig is required.")
        if not self._operation_lock.acquire(blocking=False):
            raise RuntimeError("A mission operation is already in progress.")
        try:
            with self._lifecycle_lock:
                if self._closed:
                    raise RuntimeError("Mission coordinator is closed.")
                if self._supervisor is None or self._supervisor.closed:
                    raise RuntimeError("An open flight supervisor is required.")
                if config.required_freshness > self._supervisor.max_age:
                    raise ValueError(
                        "Supervisor freshness must cover interval, lateness and timeout."
                    )
                session = self._monitoring
                if session.enabled or session.in_progress:
                    raise RuntimeError(
                        "Monitoring is already enabled or finishing an observation."
                    )
                now = time.monotonic()
                if (
                    not math.isfinite(now + config.observation_interval)
                    or now + config.observation_interval <= now
                ):
                    raise ValueError(
                        "Observation interval is not representable on the scheduling clock."
                    )
                session.config = config
                session.enabled = True
                session.generation += 1
                session.epoch = now
                session.next_due_at = now
                session.last_report = None
                session.valid_until = None
                session.issue = MonitoringIssue.AWAITING_OBSERVATION
                return self._monitoring_status()
        finally:
            self._operation_lock.release()

    def _monitoring_fault(
        self,
        now: float,
        issue: MonitoringIssue,
        detail: str,
        report: SafetyReport | None = None,
        new_occurrence: bool = False,
    ) -> None:
        session = self._monitoring
        session.valid_until = None
        session.issue = issue
        previous = session.latest_incident
        if (
            not new_occurrence
            and session.intervention_pending
            and previous is not None
            and previous.issue is issue
            and previous.detail == detail
            and previous.report is report
        ):
            return
        session.incident_sequence += 1
        incident = MonitoringIncident(
            session.incident_sequence, now, issue, detail, report
        )
        if not session.intervention_pending:
            session.first_incident = incident
            session.pending_issues.clear()
            session.pending_safety_events.clear()
            session.pending_conditions.clear()
        session.intervention_pending = True
        session.latest_incident = incident
        session.pending_issues.add(issue)
        session.pending_conditions.setdefault(issue, incident)
        if report is not None:
            for event in report.events:
                if event is not SafetyEvent.RECEIPT_HEALTHY:
                    session.pending_safety_events.add(event)
                    session.pending_conditions.setdefault(event, incident)
        logger.warning(
            "Runtime monitoring requires operator attention.",
            extra={
                "event": "runtime_monitoring_issue",
                "incident_id": incident.incident_id,
                "monitoring_issue": issue.name,
                "diagnostic": detail,
                "safety_events": [event.name for event in report.events]
                if report is not None
                else [],
            },
        )

    def _refresh_monitoring(self, now: float) -> None:
        session = self._monitoring
        recovery = self._last_recovery
        if (
            recovery is not None
            and not self._recovery_in_progress
            and not recovery.landing_confirmed
            and recovery.attempt != session.reported_recovery_attempt
        ):
            self._monitoring_fault(
                now,
                MonitoringIssue.RECOVERY_FAILED,
                f"Recovery attempt {recovery.attempt}: {recovery.diagnostic}",
                new_occurrence=True,
            )
            session.reported_recovery_attempt = recovery.attempt
        if not session.enabled or session.config is None or session.in_progress:
            return
        if self._supervisor is None or self._supervisor.closed:
            self._monitoring_fault(
                now,
                MonitoringIssue.OBSERVATION_FAILED,
                "The flight supervisor is closed or unavailable.",
                session.last_report,
            )
            return
        if (
            session.next_due_at is not None
            and now > session.next_due_at + session.config.max_schedule_lateness
        ):
            self._monitoring_fault(
                now,
                MonitoringIssue.OVERDUE,
                "Observation schedule deadline was missed.",
                session.last_report,
            )
        elif session.valid_until is not None and now >= session.valid_until:
            self._monitoring_fault(
                now,
                MonitoringIssue.EXPIRED,
                "Observation report has expired.",
                session.last_report,
            )

    def _monitoring_status(self) -> MonitoringStatus:
        session = self._monitoring
        current = (
            session.enabled
            and not session.in_progress
            and session.issue is None
            and session.valid_until is not None
        )
        return MonitoringStatus(
            session.enabled,
            session.in_progress,
            session.next_due_at,
            session.last_report,
            session.valid_until,
            current,
            session.intervention_pending
            or self._closed
            or self._stop_requested.is_set()
            or (
                self._last_recovery is not None
                and not self._recovery_in_progress
                and not self._last_recovery.landing_confirmed
            ),
            session.issue,
            session.intervention_pending,
            session.first_incident,
            session.latest_incident,
            frozenset(session.pending_issues),
            frozenset(session.pending_safety_events),
            tuple(
                sorted(
                    {
                        incident.incident_id: incident
                        for incident in session.pending_conditions.values()
                    }.values(),
                    key=lambda incident: incident.incident_id,
                )
            ),
            session.last_acknowledgment,
            self._closed,
            self._stop_requested.is_set()
            or self._manager.state is MissionState.CANCELLED,
        )

    @property
    def monitoring_status(self) -> MonitoringStatus:
        with self._lifecycle_lock:
            self._refresh_monitoring(time.monotonic())
            return self._monitoring_status()

    def _stop_monitoring(self, issue: MonitoringIssue) -> None:
        session = self._monitoring
        if session.enabled or session.in_progress:
            self._monitoring_fault(
                time.monotonic(),
                issue,
                "Local monitoring stopped; this does not confirm landing.",
                session.last_report,
            )
        session.enabled = False
        session.generation += 1
        session.next_due_at = None
        session.valid_until = None
        session.issue = issue

    def stop_monitoring(self) -> MonitoringStatus:
        """Inhibit further polls without closing the borrowed supervisor or transport."""
        with self._lifecycle_lock:
            self._stop_monitoring(
                MonitoringIssue.SHUTDOWN if self._closed else MonitoringIssue.STOPPED
            )
            return self._monitoring_status()

    def _accept_monitoring_report(
        self, report: SafetyReport, started: float, finished: float
    ) -> float:
        if self._supervisor is None or not isinstance(report, SafetyReport):
            raise ValueError("Invalid safety report.")
        observation = report.observation
        if (
            report.operator_intervention_required
            or report.events != (SafetyEvent.RECEIPT_HEALTHY,)
            or not isinstance(observation, FlightObservation)
        ):
            raise ValueError("Observation did not report healthy receipt.")
        times = (
            report.observed_at,
            observation.heartbeat_received_at,
            observation.position_received_at,
        )
        if any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            for value in times
        ):
            raise ValueError("Invalid observation timestamps.")
        heartbeat = observation.heartbeat_received_at
        position = observation.position_received_at
        if (
            heartbeat is None
            or position is None
            or not started <= report.observed_at <= finished
            or heartbeat > report.observed_at
            or position > report.observed_at
        ):
            raise ValueError(
                "Observation timestamps are outside the scheduling clock window."
            )
        config = self._monitoring.config
        if config is None:
            raise RuntimeError("Monitoring has no configuration.")
        valid_until = min(
            finished + config.max_report_age,
            heartbeat + self._supervisor.max_age,
            position + self._supervisor.max_age,
        )
        if finished >= valid_until:
            raise ValueError("Observation expired before it could be accepted.")
        return valid_until

    def monitoring_tick(self) -> MonitoringStatus:
        """Perform at most one due observation on the caller's execution context."""
        with self._lifecycle_lock:
            session = self._monitoring
            if not session.enabled:
                return self._monitoring_status()
            now = time.monotonic()
            if session.in_progress:
                self._monitoring_fault(
                    now, MonitoringIssue.BUSY, "An observation is already in progress."
                )
                return self._monitoring_status()
            self._refresh_monitoring(now)
            config = session.config
            if config is None or session.next_due_at is None:
                raise RuntimeError("Monitoring has no schedule.")
            if now < session.next_due_at:
                return self._monitoring_status()
            late = now > session.next_due_at + config.max_schedule_lateness
            generation = session.generation
            incident_at_start = session.incident_sequence
            session.in_progress = True
            session.valid_until = None
        acquired = self._operation_lock.acquire(blocking=False)
        report: SafetyReport | None = None
        issue: MonitoringIssue | None = None
        detail = ""
        try:
            if not acquired:
                issue, detail = (
                    MonitoringIssue.BUSY,
                    "A control or mission operation owns the execution window.",
                )
            elif self._supervisor is not None:
                report = self._supervisor.observe(timeout=config.observation_timeout)
        except Exception as error:
            logger.exception(
                "Runtime monitoring observation failed.",
                extra={"event": "runtime_monitoring_error"},
            )
            issue, detail = (
                MonitoringIssue.OBSERVATION_FAILED,
                f"{type(error).__name__}: {error}",
            )
        except BaseException as error:
            # Record interruption and release ownership, without swallowing process exit.
            issue, detail = (
                MonitoringIssue.INTERRUPTED,
                f"Observation interrupted: {type(error).__name__}.",
            )
            raise
        finally:
            if acquired:
                self._operation_lock.release()
            with self._lifecycle_lock:
                finished = time.monotonic()
                session.in_progress = False
                if session.generation == generation and session.enabled:
                    elapsed = finished - now
                    if issue is None and (
                        elapsed < 0 or elapsed > config.observation_timeout
                    ):
                        issue, detail = (
                            MonitoringIssue.TIMEOUT,
                            "Observation exceeded its scheduling timeout.",
                        )
                    if issue is None and late:
                        issue, detail = (
                            MonitoringIssue.OVERDUE,
                            "Observation started after its schedule deadline.",
                        )
                    if issue is None and session.incident_sequence != incident_at_start:
                        issue, detail = (
                            MonitoringIssue.BUSY,
                            "Observation was contested while in progress.",
                        )
                    session.last_report = (
                        report if isinstance(report, SafetyReport) else None
                    )
                    if isinstance(report, SafetyReport) and (
                        not isinstance(report.events, tuple)
                        or not all(
                            isinstance(event, SafetyEvent) for event in report.events
                        )
                        or not isinstance(report.operator_intervention_required, bool)
                        or not isinstance(report.detail, str)
                    ):
                        session.last_report = None
                        issue, detail = (
                            MonitoringIssue.INVALID_REPORT,
                            "Invalid safety report fields.",
                        )
                    if issue is None and isinstance(report, SafetyReport):
                        if report.operator_intervention_required or report.events != (
                            SafetyEvent.RECEIPT_HEALTHY,
                        ):
                            issue, detail = (
                                MonitoringIssue.OBSERVATION_FAILED,
                                report.detail
                                or ", ".join(event.name for event in report.events),
                            )
                        else:
                            try:
                                session.valid_until = self._accept_monitoring_report(
                                    report, now, finished
                                )
                                session.issue = None
                            except ValueError as error:
                                issue, detail = (
                                    MonitoringIssue.INVALID_REPORT,
                                    str(error),
                                )
                    elif issue is None:
                        issue, detail = (
                            MonitoringIssue.INVALID_REPORT,
                            "No safety report was returned.",
                        )
                    if issue is not None:
                        self._monitoring_fault(
                            finished,
                            issue,
                            detail,
                            session.last_report,
                            new_occurrence=True,
                        )
                    slots = (
                        math.floor(
                            (finished - session.epoch) / config.observation_interval
                        )
                        + 1
                    )
                    session.next_due_at = (
                        session.epoch + slots * config.observation_interval
                    )
        return self.monitoring_status

    def acknowledge_monitoring(self, incident_id: int, note: str) -> MonitoringStatus:
        """Acknowledge diagnostics only; never clear mission stop or resume flight."""
        if (
            isinstance(incident_id, bool)
            or not isinstance(incident_id, int)
            or incident_id <= 0
        ):
            raise ValueError("A positive incident ID is required.")
        if not isinstance(note, str) or not note.strip():
            raise ValueError("An acknowledgment note is required.")
        with self._lifecycle_lock:
            now = time.monotonic()
            self._refresh_monitoring(now)
            session = self._monitoring
            if (
                self._closed
                or self._stop_requested.is_set()
                or self._recovery_in_progress
                or (
                    self._last_recovery is not None
                    and not self._last_recovery.landing_confirmed
                )
            ):
                raise MissionPolicyRequired(
                    "Monitoring acknowledgment cannot resolve shutdown, mission cancellation or failed recovery."
                )
            if (
                session.in_progress
                or self._operation_lock.locked()
                or not self._monitoring_status().receipt_current
            ):
                raise RuntimeError(
                    "Acknowledgment requires a current uncontested observation."
                )
            if (
                not session.intervention_pending
                or session.latest_incident is None
                or session.latest_incident.incident_id != incident_id
            ):
                raise RuntimeError(
                    "Acknowledgment must match the latest pending incident ID."
                )
            session.last_acknowledgment = MonitoringAcknowledgment(
                incident_id,
                now,
                note.strip(),
                self._monitoring_status().pending_incidents,
            )
            session.intervention_pending = False
            session.pending_conditions.clear()
            session.pending_issues.clear()
            session.pending_safety_events.clear()
            logger.info(
                "Monitoring diagnostics acknowledged; no mission was resumed.",
                extra={
                    "event": "runtime_monitoring_acknowledged",
                    "incident_id": incident_id,
                    "note": note.strip(),
                },
            )
            return self._monitoring_status()

    def cancel_mission(self) -> MissionState:
        with self._lifecycle_lock:
            if self._closed:
                raise RuntimeError("Mission coordinator is closed.")
            if self._manager.state not in (MissionState.READY, MissionState.RUNNING):
                raise RuntimeError("Cancellation requires a READY or RUNNING mission.")
            self._stop_requested.set()
            if (
                self._arm_attempted
                or self._manager.state is MissionState.RUNNING
                or self._recovery_in_progress
            ):
                if self._recovery_in_progress:
                    phase = "recovery"
                elif self._takeoff_attempted:
                    phase = "TAKEOFF"
                else:
                    phase = "ARM or active flight"
                logger.warning(
                    "Mission cancellation requires operator intervention.",
                    extra={"event": "cancellation_policy_required", "phase": phase},
                )
                raise MissionPolicyRequired(
                    f"Cancellation requested during {phase}; vehicle state may be unsafe or unknown. Operator intervention is required; no automatic LAND or DISARM policy is approved."
                )
            self._manager.cancel()
            return self._manager.state

    def shutdown(self) -> None:
        """Close local observation and inhibit startup; do not close the transport."""
        with self._lifecycle_lock:
            self._closed = True
            self._stop_monitoring(MonitoringIssue.SHUTDOWN)
            self._stop_requested.set()
            requires_operator = (
                self._arm_attempted
                or self._manager.state is MissionState.RUNNING
                or self._recovery_in_progress
            )
            if not requires_operator and self._manager.state is MissionState.READY:
                self._manager.cancel()
        if self._supervisor is not None:
            self._supervisor.close()
        if requires_operator:
            logger.warning(
                "Local shutdown did not terminate the flight.",
                extra={"event": "shutdown_operator_required"},
            )
            raise MissionPolicyRequired(
                "Observation stopped; vehicle state may be unsafe or unknown. Operator intervention is required. The transport was not closed."
            )

    def _check_start_allowed(
        self, before_arm: bool = False, before_takeoff: bool = False
    ) -> None:
        with self._lifecycle_lock:
            if self._closed or self._stop_requested.is_set():
                if self._arm_attempted:
                    raise MissionPolicyRequired(
                        "Mission stop requested after ARM attempt; operator intervention is required."
                    )
                raise MissionCancellationRequested(
                    "Mission startup stopped before ARM attempt."
                )
            if self._manager.state is not MissionState.READY:
                raise RuntimeError(
                    "Mission state changed during startup; no further startup commands are allowed."
                )
            if before_arm:
                self._arm_attempted = True
            if before_takeoff:
                self._takeoff_attempted = True

    def _record_failure(self, reason: str) -> None:
        if self._manager.state in (MissionState.READY, MissionState.RUNNING):
            self._manager.fail(reason)
        else:
            logger.error(
                "Mission failure preserved a terminal state.",
                extra={
                    "event": "mission_terminal_failure",
                    "reason": reason,
                    "mission_state": self._manager.state.name,
                },
            )

    def _run_recovery(self) -> bool:
        if not self._recovery_lock.acquire(blocking=False):
            raise RuntimeError("Mission recovery is already in progress.")
        with self._lifecycle_lock:
            if self._closed or self._stop_requested.is_set():
                self._recovery_lock.release()
                raise MissionPolicyRequired(
                    "Recovery was not started because a mission stop was requested; operator intervention is required."
                )
            self._recovery_in_progress = True
        self._recovery_attempts += 1
        attempt = self._recovery_attempts
        self._last_recovery = RecoveryReport(
            attempt, False, "Landing recovery in progress."
        )
        logger.info(
            "Landing recovery requested.",
            extra={"event": "recovery_requested", "attempt": attempt},
        )
        try:
            result = self._controller.recover_landing()
            self._last_recovery = RecoveryReport(
                attempt,
                result is True,
                "Landing telemetry confirmed."
                if result is True
                else "Landing recovery was not confirmed.",
            )
            logger.log(
                logging.INFO if result is True else logging.ERROR,
                "Landing recovery finished.",
                extra={
                    "event": "recovery_finished",
                    "attempt": attempt,
                    "landing_confirmed": result is True,
                },
            )
            return result
        except KeyboardInterrupt:
            self._last_recovery = RecoveryReport(
                attempt,
                False,
                "Recovery interrupted: KeyboardInterrupt. Vehicle state may be unsafe or unknown.",
                True,
            )
            logger.warning(
                "Landing recovery interrupted.",
                extra={"event": "recovery_interrupted", "attempt": attempt},
            )
            raise
        except Exception as error:
            self._last_recovery = RecoveryReport(
                attempt, False, f"{type(error).__name__}: {error}"
            )
            logger.exception(
                "Landing recovery failed.",
                extra={"event": "recovery_failed", "attempt": attempt},
            )
            raise
        finally:
            self._recovery_in_progress = False
            self._recovery_lock.release()

    def prepare_mission(self) -> MissionState:
        if self._closed:
            raise RuntimeError("Mission coordinator is closed.")
        if not self._operation_lock.acquire(blocking=False):
            raise RuntimeError("A mission operation is already in progress.")
        try:
            return self._prepare_mission()
        finally:
            self._operation_lock.release()

    def _prepare_mission(self) -> MissionState:
        self._manager.prepare()

        try:
            self._controller.connect()
            self._check_start_allowed()

            if self._controller.verify_sitl() is not True:
                raise RuntimeError("SITL environment not confirmed.")
            self._check_start_allowed()

            if self._controller.check_preflight_state() is not True:
                raise RuntimeError("Preflight state not confirmed.")
            self._check_start_allowed()

        except KeyboardInterrupt:
            self._record_failure("Mission preparation interrupted: KeyboardInterrupt.")
            raise
        except Exception as error:
            reason = str(error).strip() or type(error).__name__
            self._record_failure(reason)
            raise

        return self._manager.state

    def _recover_after_altitude_failure(
        self, context: str, original_error: Exception | None = None
    ) -> None:
        original_reason = (
            f" Original error: {type(original_error).__name__}: {original_error}"
            if original_error is not None
            else ""
        )
        try:
            recovery_confirmed = self._run_recovery()

        except KeyboardInterrupt:
            self._record_failure(
                f"Landing recovery interrupted: KeyboardInterrupt after {context}.{original_reason} Vehicle state may be unsafe or unknown."
            )
            raise
        except Exception as recovery_error:
            raise RuntimeError(
                f"Landing recovery failed after {context}. "
                f"{type(recovery_error).__name__}: {recovery_error}{original_reason}"
            ) from recovery_error

        if recovery_confirmed is not True:
            raise RuntimeError(
                f"Landing recovery was not confirmed after {context}.{original_reason}"
            )

    def _takeoff_arm_state(self) -> str:
        try:
            armed_state = self._controller.is_armed()
        except Exception as error:
            logger.exception(
                "ARM state query failed after TAKEOFF failure.",
                extra={"event": "takeoff_arm_state_unknown"},
            )
            return f"ARM state could not be confirmed: {type(error).__name__}: {error}"
        if armed_state is True:
            return "drone remains ARMED."
        if armed_state is False:
            return "drone is DISARMED."
        return "ARM state could not be confirmed."

    def start_mission(
        self,
        altitude: float | None = None,
    ) -> MissionState:
        if self._closed:
            raise RuntimeError("Mission coordinator is closed.")
        if not self._operation_lock.acquire(blocking=False):
            raise RuntimeError("A mission operation is already in progress.")
        try:
            return self._start_mission(altitude)
        finally:
            self._operation_lock.release()

    def _start_mission(self, altitude: float | None) -> MissionState:
        if self._manager.state is not MissionState.READY:
            raise RuntimeError("Mission can only start from READY.")

        if (
            altitude is None
            or isinstance(altitude, bool)
            or not isinstance(altitude, (int, float))
            or not math.isfinite(altitude)
            or altitude <= 0
        ):
            raise ValueError("Takeoff altitude must be a finite positive number.")

        takeoff_context = ""
        try:
            self._check_start_allowed()
            guided_confirmed = self._controller.set_flight_mode("GUIDED")

            if guided_confirmed is not True:
                raise RuntimeError("GUIDED mode verification failed.")

            self._check_start_allowed(before_arm=True)
            armed_confirmed = self._controller.arm()

            if armed_confirmed is not True:
                raise RuntimeError("ARM verification failed.")

            self._check_start_allowed(before_takeoff=True)
            try:
                takeoff_accepted = self._controller.takeoff(altitude)
            except Exception:
                takeoff_context = f" {self._takeoff_arm_state()}"
                raise

            if takeoff_accepted is not True:
                raise RuntimeError(
                    f"TAKEOFF verification failed: {self._takeoff_arm_state()}"
                )

            self._check_start_allowed()
            try:
                altitude_confirmed = self._controller.wait_until_altitude(altitude)

            except (MissionCancellationRequested, MissionPolicyRequired):
                raise
            except Exception as error:
                try:
                    self._check_start_allowed()
                except (
                    MissionPolicyRequired,
                    MissionCancellationRequested,
                ) as stop_error:
                    raise MissionPolicyRequired(
                        f"{stop_error} Original altitude error: {type(error).__name__}: {error}"
                    ) from error
                if isinstance(error, TimeoutError):
                    context = "altitude timeout"
                elif isinstance(error, ConnectionError):
                    context = "altitude connection error"
                else:
                    context = "altitude telemetry error"
                self._recover_after_altitude_failure(context, error)
                raise

            self._check_start_allowed()
            if altitude_confirmed is not True:
                self._recover_after_altitude_failure("altitude verification failure")
                raise RuntimeError("Altitude verification failed.")

            self._check_start_allowed()
            current_mode = self._controller.get_flight_mode()

            if current_mode != "GUIDED":
                raise RuntimeError("GUIDED mode lost after takeoff.")
            self._check_start_allowed()

        except KeyboardInterrupt:
            recovery_detail = (
                f" Recovery: {self._last_recovery.diagnostic}"
                if self._last_recovery is not None
                else ""
            )
            self._record_failure(
                f"Mission start interrupted: KeyboardInterrupt. Vehicle state may be unsafe or unknown.{recovery_detail}"
            )
            raise
        except Exception as exc:
            reason = str(exc).strip() or type(exc).__name__
            self._record_failure(f"Mission start failed: {reason}{takeoff_context}")
            raise

        reason = "Mission execution is not implemented yet."

        try:
            recovery_confirmed = self._run_recovery()
        except KeyboardInterrupt:
            self._record_failure(
                f"{reason} Landing recovery interrupted: KeyboardInterrupt. Vehicle state may be unsafe or unknown."
            )
            raise
        except Exception as recovery_error:
            failure_reason = f"{reason} Landing recovery failed: {recovery_error}"
            self._record_failure(failure_reason)
            raise RuntimeError(failure_reason) from recovery_error

        if recovery_confirmed is not True:
            failure_reason = f"{reason} Landing recovery was not confirmed."
            self._record_failure(failure_reason)
            raise RuntimeError(failure_reason)

        if self._stop_requested.is_set():
            failure_reason = f"{reason} Cancellation or shutdown was requested during recovery; operator intervention is required."
            self._record_failure(failure_reason)
            raise MissionPolicyRequired(failure_reason)

        self._record_failure(reason)
        raise NotImplementedError(reason)
