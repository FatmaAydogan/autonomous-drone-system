"""Passive review of declared startup evidence and existing monitoring snapshots.

This module never starts/resumes a mission, reads a source, samples a clock or
authorizes flight. Software predicates are separate from operational approval.
All local timestamps must share the existing monitoring monotonic clock origin.
"""

from dataclasses import dataclass

from autonomy.flight_supervisor import SafetyEvent, SafetyReport
from autonomy.mission_coordinator import MonitoringStatus, RecoveryReport
from autonomy.mission_manager import MissionState
from numeric_validation import is_finite_number
from telemetry.flight_observation import FlightObservation, PositionSnapshot
from telemetry.observation_validation import observation_issues


def _time(value: float, name: str, *, positive: bool = False) -> None:
    if not is_finite_number(value) or value < 0 or (positive and value == 0):
        raise ValueError(
            f"{name} must be finite and {'positive' if positive else 'nonnegative'}."
        )


@dataclass(frozen=True, slots=True)
class ExecutionReviewRequirements:
    """Caller-supplied review bounds, not approved operational thresholds.

    Altitude is metres relative to the same home reference as PositionSnapshot.
    Tolerance is a review predicate, not a change to the driver's 95% threshold.
    No numerical budget has a default inferred from hardware or flight policy.
    """

    target_altitude_m: float
    altitude_tolerance_m: float
    max_startup_age_s: float
    max_telemetry_age_s: float
    max_schedule_lateness_s: float
    expected_system: int
    expected_component: int

    def __post_init__(self) -> None:
        for name in ("target_altitude_m", "max_startup_age_s", "max_telemetry_age_s"):
            _time(getattr(self, name), name, positive=True)
        for name in ("altitude_tolerance_m", "max_schedule_lateness_s"):
            _time(getattr(self, name), name)
        for name in ("expected_system", "expected_component"):
            value = getattr(self, name)
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 1 <= value <= 255
            ):
                raise ValueError(f"{name} must be an integer in 1..255.")


@dataclass(frozen=True, slots=True)
class StartupEvidence:
    """Declared command-verification outcomes; not fabricated by this reviewer.

    verified_at is completion of the declared verification sequence, not a new
    timestamp for cached telemetry. These booleans alone do not prove takeoff.
    """

    guided_confirmed: bool
    arm_confirmed: bool
    takeoff_accepted: bool
    altitude_confirmed: bool
    verified_at: float

    def __post_init__(self) -> None:
        for name in (
            "guided_confirmed",
            "arm_confirmed",
            "takeoff_accepted",
            "altitude_confirmed",
        ):
            if not isinstance(getattr(self, name), bool):
                raise TypeError(f"{name} must be a boolean.")
        _time(self.verified_at, "startup verification time")


@dataclass(frozen=True, slots=True)
class ExecutionReview:
    checked_at: float
    unmet_preconditions: tuple[str, ...]

    def __post_init__(self) -> None:
        _time(self.checked_at, "review time")
        if not isinstance(self.unmet_preconditions, tuple) or any(
            not isinstance(item, str) or not item.strip()
            for item in self.unmet_preconditions
        ):
            raise TypeError("Unmet preconditions must be an immutable tuple of names.")

    @property
    def software_preconditions_met(self) -> bool:
        return not self.unmet_preconditions

    @property
    def execution_enabled(self) -> bool:
        return False

    @property
    def operational_blockers(self) -> tuple[str, ...]:
        return (
            "MISSION_EXECUTION_NOT_IMPLEMENTED",
            "ACTIVE_FLIGHT_POLICY_UNAPPROVED",
            "SITL_EXECUTION_VERIFICATION_MISSING",
            "SOURCE_GENERATION_AGE_UNVERIFIED",
        )


def review_execution_preconditions(
    requirements: ExecutionReviewRequirements,
    *,
    mission_state: MissionState,
    monitoring: MonitoringStatus,
    startup: StartupEvidence | None,
    now: float,
    recovery_in_progress: bool = False,
    last_recovery: RecoveryReport | None = None,
) -> ExecutionReview:
    """Review existing values only, with deterministic ordered failure names.

    No Coordinator/Controller method is called. A positive software assessment
    never removes the execution guard or overrides incidents/failsafe/operator
    authority. Re-evaluate using fresh caller snapshots before considering use.
    """
    if not isinstance(requirements, ExecutionReviewRequirements):
        raise TypeError("ExecutionReviewRequirements is required.")
    if not isinstance(mission_state, MissionState) or not isinstance(
        monitoring, MonitoringStatus
    ):
        raise TypeError("MissionState and MonitoringStatus are required.")
    if startup is not None and not isinstance(startup, StartupEvidence):
        raise TypeError("Expected StartupEvidence or None.")
    if not isinstance(recovery_in_progress, bool):
        raise TypeError("Recovery flag must be boolean.")
    if last_recovery is not None and not isinstance(last_recovery, RecoveryReport):
        raise TypeError("Expected RecoveryReport or None.")
    _time(now, "current monotonic time")
    gaps: list[str] = []
    if mission_state is not MissionState.READY:
        gaps.append("MISSION_NOT_READY")
    if monitoring.shutdown_requested is not False:
        gaps.append("SHUTDOWN_REQUESTED")
    if monitoring.cancellation_requested is not False:
        gaps.append("CANCELLATION_REQUESTED")
    if recovery_in_progress:
        gaps.append("RECOVERY_IN_PROGRESS")
    if last_recovery is not None and last_recovery.landing_confirmed is not True:
        gaps.append("RECOVERY_UNCONFIRMED")
    if (
        monitoring.operator_intervention_required is not False
        or monitoring.intervention_pending is not False
    ):
        gaps.append("OPERATOR_INTERVENTION_PENDING")
    if (
        monitoring.pending_issues
        or monitoring.pending_safety_events
        or monitoring.pending_incidents
    ):
        gaps.append("PENDING_SAFETY_INCIDENTS")
    if (
        monitoring.enabled is not True
        or monitoring.in_progress is not False
        or monitoring.issue is not None
    ):
        gaps.append("SUPERVISION_NOT_ACTIVE")
    valid_until = monitoring.valid_until
    if (
        monitoring.receipt_current is not True
        or not is_finite_number(valid_until)
        or valid_until is None
        or now >= valid_until
    ):
        gaps.append("SUPERVISION_NOT_CURRENT")
    due = monitoring.next_due_at
    if (
        due is None
        or not is_finite_number(due)
        or due < 0
        or now - due > requirements.max_schedule_lateness_s
    ):
        gaps.append("SUPERVISION_SCHEDULE_OVERDUE")
    if startup is None:
        gaps.append("STARTUP_EVIDENCE_MISSING")
    else:
        for name in (
            "guided_confirmed",
            "arm_confirmed",
            "takeoff_accepted",
            "altitude_confirmed",
        ):
            if getattr(startup, name) is not True:
                gaps.append(name.upper() + "_MISSING")
        if not 0 <= now - startup.verified_at <= requirements.max_startup_age_s:
            gaps.append("STARTUP_EVIDENCE_NOT_CURRENT")
    report = monitoring.last_report
    if not isinstance(report, SafetyReport):
        gaps.append("SAFETY_REPORT_MISSING")
        return ExecutionReview(now, tuple(gaps))
    if report.operator_intervention_required is not False or report.events != (
        SafetyEvent.RECEIPT_HEALTHY,
    ):
        gaps.append("SAFETY_REPORT_UNHEALTHY")
    if (
        not is_finite_number(report.observed_at)
        or report.observed_at < 0
        or not 0 <= now - report.observed_at <= requirements.max_telemetry_age_s
    ):
        gaps.append("SAFETY_REPORT_NOT_CURRENT")
    observation = report.observation
    if not isinstance(observation, FlightObservation):
        gaps.append("OBSERVATION_MISSING")
        return ExecutionReview(now, tuple(gaps))
    if observation.flight_mode != "GUIDED":
        gaps.append("GUIDED_MODE_NOT_CURRENT")
    if observation.armed is not True:
        gaps.append("ARM_STATE_NOT_CURRENT")
    if (
        isinstance(observation.invalid_messages, bool)
        or not isinstance(observation.invalid_messages, int)
        or observation.invalid_messages != 0
        or observation_issues(observation)
    ):
        gaps.append("INVALID_TELEMETRY")
    for name, received in (
        ("HEARTBEAT", observation.heartbeat_received_at),
        ("POSITION", observation.position_received_at),
    ):
        if (
            received is None
            or not is_finite_number(received)
            or received < 0
            or not 0 <= now - received <= requirements.max_telemetry_age_s
        ):
            gaps.append(name + "_NOT_CURRENT")
        elif not is_finite_number(report.observed_at) or received > report.observed_at:
            gaps.append(name + "_AFTER_REPORT")
        elif startup is not None and received < startup.verified_at:
            gaps.append(name + "_PREDATES_STARTUP_VERIFICATION")
    position = observation.position
    if not isinstance(position, PositionSnapshot):
        gaps.append("VALIDATED_POSITION_MISSING")
    else:
        if (position.system_id, position.component_id) != (
            requirements.expected_system,
            requirements.expected_component,
        ):
            gaps.append("POSITION_SOURCE_MISMATCH")
        if (
            position.received_at != observation.position_received_at
            or position.relative_altitude_m != observation.relative_altitude
        ):
            gaps.append("POSITION_SNAPSHOT_INCONSISTENT")
        if (
            abs(position.relative_altitude_m - requirements.target_altitude_m)
            > requirements.altitude_tolerance_m
        ):
            gaps.append("TARGET_ALTITUDE_NOT_CONFIRMED")
    return ExecutionReview(now, tuple(gaps))
