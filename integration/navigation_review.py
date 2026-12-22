"""Passive route/arrival integration over existing navigation algorithms.

No clock sampling, telemetry acquisition, waypoint progression or flight policy.
Declared clock/frame metadata establishes compatibility, never physical truth.
"""

from dataclasses import dataclass

from autonomy.flight_supervisor import SafetyEvent, SafetyReport
from autonomy.mission_coordinator import MonitoringStatus
from autonomy.mission_manager import MissionState
from landing_interfaces.exchange import ClockDomain, ReferenceFrame
from navigation.arrival import has_reached_waypoint
from navigation.route import Route
from navigation.waypoint import Waypoint, validated_waypoint_values
from numeric_validation import is_finite_number
from telemetry.flight_observation import FlightObservation, PositionSnapshot
from telemetry.observation_validation import observation_issues


@dataclass(frozen=True, slots=True)
class RouteSnapshot:
    """Ordered numeric targets; no mutable Waypoint references or flight authority.

    Value equality detects membership/order/coordinate changes, not identity-only
    replacement, mutation reverted between reads, or concurrent atomicity.
    """

    values: tuple[tuple[float, float, float], ...]

    def __post_init__(self) -> None:
        if not isinstance(self.values, tuple):
            raise TypeError("Route values must be an immutable tuple.")
        for values in self.values:
            if not isinstance(values, tuple) or len(values) != 3:
                raise TypeError("Each target must be a coordinate triple.")
            Waypoint(*values)  # Reuse producer-owned numeric validation.


def capture_route(route: Route) -> RouteSnapshot:
    """Capture the current route without modifying its membership or targets."""
    if not isinstance(route, Route):
        raise TypeError("Route is required.")
    return RouteSnapshot(
        tuple(validated_waypoint_values(target) for target in route.get_waypoints())
    )


@dataclass(frozen=True, slots=True)
class ArrivalReviewRequirements:
    max_receipt_age_s: float
    max_schedule_lateness_s: float
    horizontal_tolerance_m: float
    altitude_tolerance_m: float
    expected_system: int
    expected_component: int
    receipt_clock: ClockDomain
    frame: ReferenceFrame

    def __post_init__(self) -> None:
        for name in (
            "max_receipt_age_s",
            "max_schedule_lateness_s",
            "horizontal_tolerance_m",
            "altitude_tolerance_m",
        ):
            value = getattr(self, name)
            if (
                not is_finite_number(value)
                or value < 0
                or (name != "max_schedule_lateness_s" and value == 0)
            ):
                raise ValueError(f"Invalid {name}.")
        for value in (self.expected_system, self.expected_component):
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 1 <= value <= 255
            ):
                raise ValueError(
                    "Expected source identities must be integers in 1..255."
                )
        if not isinstance(self.receipt_clock, ClockDomain) or not isinstance(
            self.frame, ReferenceFrame
        ):
            raise TypeError("ClockDomain and ReferenceFrame are required.")


@dataclass(frozen=True, slots=True)
class ArrivalAssessment:
    checked_at: float
    mission_state: MissionState
    route: RouteSnapshot | None
    waypoint_index: int
    position: PositionSnapshot | None
    proximity_met: bool | None
    timed_out: bool
    blockers: tuple[str, ...]
    uncertainties: tuple[str, ...]

    @property
    def available(self) -> bool:
        return (
            not self.blockers
            and self.position is not None
            and self.proximity_met is not None
        )

    @property
    def arrival_confirmed(self) -> bool:
        return False

    @property
    def execution_enabled(self) -> bool:
        return False

    @property
    def source_age_verified(self) -> bool:
        return False


def review_arrival(
    requirements: ArrivalReviewRequirements,
    *,
    mission_state: MissionState,
    monitoring: MonitoringStatus,
    route: Route | None,
    expected_route: RouteSnapshot | None,
    waypoint_index: int,
    now: float,
    declared_clock: ClockDomain | None,
    declared_frame: ReferenceFrame | None,
    deadline: float | None,
    recovery_in_progress: bool,
) -> ArrivalAssessment:
    """Assess one caller-supplied snapshot, never advance/complete a mission.

    READY permits a passive preview; RUNNING is only a supplied state label.
    The caller owns synchronization, frame/home agreement and the deadline's
    monotonic origin. No default flight threshold, dwell or timeout is inferred.
    """
    if not isinstance(requirements, ArrivalReviewRequirements):
        raise TypeError("ArrivalReviewRequirements is required.")
    if not isinstance(mission_state, MissionState) or not isinstance(
        monitoring, MonitoringStatus
    ):
        raise TypeError("MissionState and MonitoringStatus are required.")
    if route is not None and not isinstance(route, Route):
        raise TypeError("Expected Route or None.")
    if expected_route is not None and not isinstance(expected_route, RouteSnapshot):
        raise TypeError("Expected RouteSnapshot or None.")
    if declared_clock is not None and not isinstance(declared_clock, ClockDomain):
        raise TypeError("Expected ClockDomain or None.")
    if declared_frame is not None and not isinstance(declared_frame, ReferenceFrame):
        raise TypeError("Expected ReferenceFrame or None.")
    if (
        isinstance(waypoint_index, bool)
        or not isinstance(waypoint_index, int)
        or waypoint_index < 0
    ):
        raise ValueError("Waypoint index must be a nonnegative integer.")
    if not is_finite_number(now) or now < 0:
        raise ValueError("Invalid current monotonic time.")
    if deadline is not None and (not is_finite_number(deadline) or deadline < 0):
        raise ValueError("Invalid monotonic arrival deadline.")
    if not isinstance(recovery_in_progress, bool):
        raise TypeError("Recovery flag must be boolean.")
    gaps: list[str] = []
    uncertainty = ["SOURCE_GENERATION_AGE_UNVERIFIED", "ARRIVAL_STABILITY_UNVERIFIED"]
    expired = deadline is not None and now >= deadline
    if deadline is None:
        uncertainty.append("ARRIVAL_DEADLINE_UNSPECIFIED")
    elif expired:
        gaps.append("ARRIVAL_DEADLINE_EXPIRED")
    if mission_state not in (MissionState.READY, MissionState.RUNNING):
        gaps.append("MISSION_STATE_INCOMPATIBLE")
    if monitoring.shutdown_requested is not False:
        gaps.append("SHUTDOWN")
    if monitoring.cancellation_requested is not False:
        gaps.append("CANCELLED")
    if recovery_in_progress:
        gaps.append("RECOVERY_IN_PROGRESS")
    if (
        monitoring.operator_intervention_required is not False
        or monitoring.intervention_pending is not False
        or monitoring.pending_incidents
        or monitoring.pending_issues
        or monitoring.pending_safety_events
    ):
        gaps.append("OPERATOR_INTERVENTION_PENDING")
    if (
        monitoring.enabled is not True
        or monitoring.in_progress is not False
        or monitoring.issue is not None
        or monitoring.receipt_current is not True
    ):
        gaps.append("MONITORING_UNAVAILABLE")
    if declared_clock is None:
        gaps.append("RECEIPT_CLOCK_UNVERIFIED")
    elif declared_clock != requirements.receipt_clock:
        gaps.append("RECEIPT_CLOCK_MISMATCH")
    if declared_frame is None:
        gaps.append("FRAME_UNVERIFIED")
    elif declared_frame != requirements.frame:
        gaps.append("FRAME_MISMATCH")
    current_route = None
    if route is None:
        gaps.append("ROUTE_UNAVAILABLE")
    else:
        try:
            current_route = capture_route(route)
        except (TypeError, ValueError, AttributeError):
            gaps.append("ROUTE_INVALID")
        else:
            if not current_route.values:
                gaps.append("ROUTE_EMPTY")
            elif waypoint_index >= len(current_route.values):
                gaps.append("WAYPOINT_INDEX_OUT_OF_RANGE")
            if expected_route is None:
                gaps.append("ROUTE_BASELINE_UNVERIFIED")
            elif current_route != expected_route:
                gaps.append("ROUTE_CHANGED")
    # Compare times only after receipt clock identities agree.
    if declared_clock == requirements.receipt_clock:
        until = monitoring.valid_until
        due = monitoring.next_due_at
        if not is_finite_number(until) or until is None or now >= until:
            gaps.append("MONITORING_EXPIRED")
        if (
            not is_finite_number(due)
            or due is None
            or due < 0
            or now - due > requirements.max_schedule_lateness_s
        ):
            gaps.append("MONITORING_SCHEDULE_OVERDUE")
    position = None
    proximity = None
    if not gaps:
        report = monitoring.last_report
        if not isinstance(report, SafetyReport):
            gaps.append("REPORT_UNAVAILABLE")
        elif report.operator_intervention_required is not False or report.events != (
            SafetyEvent.RECEIPT_HEALTHY,
        ):
            gaps.append("REPORT_UNHEALTHY")
        else:
            observation = report.observation
            if not isinstance(observation, FlightObservation):
                gaps.append("OBSERVATION_UNAVAILABLE")
            elif (
                observation_issues(observation, require_known_state=True)
                or observation.invalid_messages
            ):
                gaps.append("OBSERVATION_INVALID")
            elif not isinstance(observation.position, PositionSnapshot):
                gaps.append("POSITION_UNAVAILABLE")
            else:
                candidate = observation.position
                if (candidate.system_id, candidate.component_id) != (
                    requirements.expected_system,
                    requirements.expected_component,
                ):
                    gaps.append("POSITION_SOURCE_MISMATCH")
                times = (
                    report.observed_at,
                    observation.heartbeat_received_at,
                    observation.position_received_at,
                )
                if any(
                    value is None
                    or not is_finite_number(value)
                    or value < 0
                    or not 0 <= now - value <= requirements.max_receipt_age_s
                    for value in times
                ):
                    gaps.append("TELEMETRY_NOT_CURRENT")
                elif observation.heartbeat_received_at is not None and (
                    observation.heartbeat_received_at > report.observed_at
                    or candidate.received_at > report.observed_at
                ):
                    gaps.append("REPORT_PREDATES_TELEMETRY")
                if not gaps and current_route is not None:
                    target = Waypoint(*current_route.values[waypoint_index])
                    proximity = has_reached_waypoint(
                        candidate.latitude,
                        candidate.longitude,
                        candidate.relative_altitude_m,
                        target,
                        requirements.horizontal_tolerance_m,
                        requirements.altitude_tolerance_m,
                    )
                    position = candidate
    return ArrivalAssessment(
        now,
        mission_state,
        current_route,
        waypoint_index,
        position,
        proximity,
        expired,
        tuple(gaps),
        tuple(uncertainty),
    )
