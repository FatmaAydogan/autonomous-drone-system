"""Pure advisory contracts; no mission state, transport, clock or control authority.

Evidence is caller-declared and must refer to the same assessment instant.
A positive software review never enables execution or approves flight policy.
"""

from dataclasses import dataclass, fields
from enum import Enum

from autonomy.execution_review import (
    ExecutionReview,
    ExecutionReviewRequirements,
    StartupEvidence,
    review_execution_preconditions,
)
from autonomy.mission_coordinator import MonitoringStatus, RecoveryReport
from autonomy.mission_manager import MissionState
from navigation.route import Route


class EvidenceStatus(Enum):
    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    UNAVAILABLE = "unavailable"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class ExecutionEvidence:
    """Additional declared evidence, not new telemetry or an approval mechanism.

    VERIFIED is useful for synthetic tests or separately established evidence.
    Current flight snapshots do not establish these facts. No timeout, GPS/EKF,
    battery, sensor or flight policy threshold is inferred here.
    """

    connection_ownership: EvidenceStatus = EvidenceStatus.UNVERIFIED
    gps_health: EvidenceStatus = EvidenceStatus.UNAVAILABLE
    ekf_health: EvidenceStatus = EvidenceStatus.UNAVAILABLE
    battery_health: EvidenceStatus = EvidenceStatus.UNAVAILABLE
    sensor_health: EvidenceStatus = EvidenceStatus.UNAVAILABLE
    failsafe_status: EvidenceStatus = EvidenceStatus.UNVERIFIED
    home_reference: EvidenceStatus = EvidenceStatus.UNVERIFIED
    source_generation_age: EvidenceStatus = EvidenceStatus.UNVERIFIED

    def __post_init__(self) -> None:
        for field in fields(self):
            if not isinstance(getattr(self, field.name), EvidenceStatus):
                raise TypeError(f"{field.name} must be an EvidenceStatus.")


@dataclass(frozen=True, slots=True)
class PrerequisiteGap:
    name: str
    status: EvidenceStatus


@dataclass(frozen=True, slots=True)
class LifecycleEligibility:
    startup_review: ExecutionReview
    gaps: tuple[PrerequisiteGap, ...]
    waypoint_count: int | None

    @property
    def software_preconditions_met(self) -> bool:
        return self.startup_review.software_preconditions_met and not self.gaps

    @property
    def execution_enabled(self) -> bool:
        return False

    @property
    def operational_blockers(self) -> tuple[str, ...]:
        return self.startup_review.operational_blockers + (
            "WAYPOINT_EXECUTION_POLICY_UNAPPROVED",
            "ARRIVAL_COMPLETION_POLICY_UNAPPROVED",
        )


def review_execution_eligibility(
    requirements: ExecutionReviewRequirements,
    *,
    mission_state: MissionState,
    monitoring: MonitoringStatus,
    startup: StartupEvidence | None,
    now: float,
    evidence: ExecutionEvidence | None = None,
    route: Route | None = None,
    recovery_in_progress: bool = False,
    last_recovery: RecoveryReport | None = None,
) -> LifecycleEligibility:
    """Compose existing receipt/startup checks with missing evidence and route checks.

    Read a route membership snapshot once, using its existing validation API.
    This validates numeric targets only, not airspace, home/frame agreement,
    feasible paths, arrival dwell, deadlines or a safe mission end state.
    Route/monitoring snapshots must be coordinated by their caller; this function
    provides neither an atomic snapshot nor a cache lease for future execution.
    """
    if evidence is None:
        evidence = ExecutionEvidence()
    if not isinstance(evidence, ExecutionEvidence):
        raise TypeError("ExecutionEvidence is required.")
    if route is not None and not isinstance(route, Route):
        raise TypeError("Expected Route or None.")
    review = review_execution_preconditions(
        requirements,
        mission_state=mission_state,
        monitoring=monitoring,
        startup=startup,
        now=now,
        recovery_in_progress=recovery_in_progress,
        last_recovery=last_recovery,
    )
    gaps = [
        PrerequisiteGap(name, EvidenceStatus.UNVERIFIED)
        for name in review.unmet_preconditions
    ]
    for field in fields(evidence):
        status = getattr(evidence, field.name)
        if status is not EvidenceStatus.VERIFIED:
            gaps.append(PrerequisiteGap(field.name.upper(), status))
    count = None
    if route is None:
        gaps.append(PrerequisiteGap("ROUTE", EvidenceStatus.UNAVAILABLE))
    else:
        try:
            count = len(route.get_waypoints())
        except (TypeError, ValueError, AttributeError):
            gaps.append(PrerequisiteGap("ROUTE", EvidenceStatus.FAILED))
        else:
            if count == 0:
                gaps.append(PrerequisiteGap("ROUTE_EMPTY", EvidenceStatus.FAILED))
    return LifecycleEligibility(review, tuple(gaps), count)


class LifecycleEvent(Enum):
    PREPARATION = "preparation"
    EXECUTION_REQUEST = "execution_request"
    WAYPOINT_PROGRESSION = "waypoint_progression"
    ARRIVAL_VERIFICATION = "arrival_verification"
    MISSION_COMPLETION = "mission_completion"
    CONNECTION_LOSS = "connection_loss"
    TIMEOUT = "timeout"
    STALE_TELEMETRY = "stale_telemetry"
    INVALID_POSITION = "invalid_position"
    GPS_EKF_LOSS = "gps_ekf_loss"
    LOW_BATTERY = "low_battery"
    SENSOR_FAILURE = "sensor_failure"
    ARRIVAL_TIMEOUT = "arrival_timeout"
    CANCELLATION = "cancellation"
    SHUTDOWN = "shutdown"
    RECOVERY_HANDOFF = "recovery_handoff"
    OPERATOR_INTERVENTION = "operator_intervention"


@dataclass(frozen=True, slots=True)
class LifecycleEventReview:
    event: LifecycleEvent
    mission_state: MissionState
    state_compatible: bool
    diagnostics: tuple[str, ...]
    policy_reference: str

    @property
    def execution_enabled(self) -> bool:
        return False

    @property
    def transition_applied(self) -> bool:
        return False


_PROPOSED_EXECUTION_EVENTS = frozenset(
    (
        LifecycleEvent.WAYPOINT_PROGRESSION,
        LifecycleEvent.ARRIVAL_VERIFICATION,
        LifecycleEvent.MISSION_COMPLETION,
    )
)


def review_lifecycle_event(
    event: LifecycleEvent,
    mission_state: MissionState,
    *,
    recovery_in_progress: bool,
    intervention_pending: bool,
) -> LifecycleEventReview:
    """Describe a synthetic event's compatibility; never apply a state transition.

    Uses existing MissionState names, not another state machine. Compatibility
    describes where a request could be discussed, not that it is permitted.
    Failure events are declarations, not detection of physical vehicle faults.
    Policy identifiers refer to the local proposed safety policy register.
    """
    if not isinstance(event, LifecycleEvent) or not isinstance(
        mission_state, MissionState
    ):
        raise TypeError("LifecycleEvent and MissionState are required.")
    if not isinstance(recovery_in_progress, bool) or not isinstance(
        intervention_pending, bool
    ):
        raise TypeError("Recovery and intervention flags must be booleans.")
    diagnostics: list[str] = []
    states: tuple[MissionState, ...] = (MissionState.READY, MissionState.RUNNING)
    policy = "S9-POL-03"
    if event is LifecycleEvent.PREPARATION:
        states = (MissionState.IDLE,)
        policy = "S9-POL-01"
        diagnostics.append("EXISTING_PREPARATION_API_ONLY")
    elif event is LifecycleEvent.EXECUTION_REQUEST:
        states = (MissionState.READY,)
        policy = "S9-POL-01"
        diagnostics.append("MISSION_EXECUTION_UNSUPPORTED")
    elif event in _PROPOSED_EXECUTION_EVENTS:
        states = (MissionState.RUNNING,)
        policy = "S9-POL-02"
        diagnostics.append("PROPOSED_EXECUTION_CONTRACT_UNAPPROVED")
    elif event in (LifecycleEvent.CANCELLATION, LifecycleEvent.SHUTDOWN):
        policy = "S9-POL-04"
        if event is LifecycleEvent.SHUTDOWN:
            states = tuple(MissionState)
        diagnostics.append(
            "OPERATOR_INTERVENTION_REQUIRED"
            if mission_state is MissionState.RUNNING or recovery_in_progress
            else "ARM_HISTORY_UNVERIFIED_USE_EXISTING_LIFECYCLE_API"
        )
    elif event is LifecycleEvent.RECOVERY_HANDOFF:
        policy = "S9-POL-05"
        diagnostics.append("RECOVERY_POLICY_APPROVAL_REQUIRED")
    elif event is LifecycleEvent.OPERATOR_INTERVENTION:
        states = tuple(MissionState)
        policy = "S9-POL-06"
        diagnostics.append("NO_AUTOMATIC_ACKNOWLEDGMENT")
    else:
        diagnostics.append("FAULT_POLICY_APPROVAL_REQUIRED")
    compatible = mission_state in states
    if not compatible:
        diagnostics.append("INCOMPATIBLE_MISSION_STATE")
    if recovery_in_progress:
        diagnostics.append("RECOVERY_ALREADY_IN_PROGRESS")
    if intervention_pending:
        diagnostics.append("OPERATOR_INTERVENTION_PENDING")
    return LifecycleEventReview(
        event, mission_state, compatible, tuple(diagnostics), policy
    )
