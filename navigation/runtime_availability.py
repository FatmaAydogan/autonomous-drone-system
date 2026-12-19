"""Derive navigation availability from live monitoring; never schedule or control."""

import time
from dataclasses import dataclass

from autonomy.mission_coordinator import MissionCoordinator, MonitoringStatus
from navigation.observation_adapter import NavigationDataExpired, position_from_report
from numeric_validation import is_finite_number
from telemetry.flight_observation import PositionSnapshot


@dataclass(frozen=True)
class NavigationAvailability:
    """Instantaneous receipt usability, not permission to control or resume flight.

    No lifecycle is stored here. Re-evaluate rather than caching this result.
    The original monitoring status remains available for diagnostic details.
    """

    checked_at: float
    monitoring: MonitoringStatus
    position: PositionSnapshot | None = None
    valid_until: float | None = None
    reason: str | None = None
    detail: str = ""

    @property
    def available(self) -> bool:
        return self.position is not None and self.reason is None

    @property
    def source_age_verified(self) -> bool:
        return False


def _blocked_reason(status: MonitoringStatus) -> str | None:
    if status.shutdown_requested:
        return "SHUTDOWN"
    if status.cancellation_requested:
        return "CANCELLED"
    if not status.enabled:
        return status.issue.name if status.issue is not None else "MONITORING_STOPPED"
    if status.in_progress:
        return "OBSERVATION_IN_PROGRESS"
    if status.issue is not None:
        return status.issue.name
    if status.operator_intervention_required or status.intervention_pending:
        return "OPERATOR_INTERVENTION"
    if not status.receipt_current or status.valid_until is None:
        return "UNAVAILABLE"
    if status.last_report is None:
        return "MISSING_REPORT"
    return None


def navigation_availability(
    coordinator: MissionCoordinator,
    max_age_s: float,
    *,
    expected_system: int,
    expected_component: int,
) -> NavigationAvailability:
    """Read live status and reuse snapshot validation without observing telemetry.

    Status access may refresh the existing coordinator's expiry diagnostics.
    It does not tick, acknowledge, start/stop monitoring, or mutate mission state.
    A second live status read rejects lifecycle changes during conversion.
    Like every snapshot, the result cannot guarantee future or atomic flight safety.
    """
    status = coordinator.monitoring_status
    now = time.monotonic()
    reason = _blocked_reason(status)
    if reason is not None:
        return NavigationAvailability(now, status, reason=reason)
    report = status.last_report
    if report is None:
        return NavigationAvailability(now, status, reason="MISSING_REPORT")
    try:
        position_from_report(
            report,
            max_age_s,
            expected_system=expected_system,
            expected_component=expected_component,
            now=now,
        )
    except NavigationDataExpired as error:
        return NavigationAvailability(now, status, reason="EXPIRED", detail=str(error))
    except (TypeError, ValueError) as error:
        return NavigationAvailability(now, status, reason="INVALID", detail=str(error))
    observation = report.observation
    if observation is None or observation.position is None:
        return NavigationAvailability(now, status, reason="INVALID")
    heartbeat = observation.heartbeat_received_at
    if heartbeat is None:
        return NavigationAvailability(now, status, reason="INVALID")
    # The adapter already validated all receipt times. This is their combined
    # expiry bound, not a second copy of numeric/source validation.
    navigation_until = min(
        report.observed_at + max_age_s,
        heartbeat + max_age_s,
        observation.position.received_at + max_age_s,
    )
    latest = coordinator.monitoring_status
    finished = time.monotonic()
    reason = _blocked_reason(latest)
    if reason is not None:
        return NavigationAvailability(finished, latest, reason=reason)
    if latest != status:
        return NavigationAvailability(finished, latest, reason="MONITORING_CHANGED")
    if not is_finite_number(finished) or finished < now:
        return NavigationAvailability(finished, latest, reason="INVALID_CLOCK")
    # Preserve runtime's exclusive deadline and the adapter's inclusive age limit.
    if (
        latest.valid_until is None
        or finished >= latest.valid_until
        or finished > navigation_until
    ):
        return NavigationAvailability(finished, latest, reason="EXPIRED")
    # An upper bound, never a cache lease. Re-read live availability before use;
    # a lifecycle change can invalidate the snapshot at any instant.
    return NavigationAvailability(
        finished,
        latest,
        position=observation.position,
        valid_until=min(latest.valid_until, navigation_until),
    )
