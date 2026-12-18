"""Passive conversion of receipt-valid reports; no transport or mission access."""

import time

from autonomy.flight_supervisor import SafetyEvent, SafetyReport
from navigation.arrival import has_reached_waypoint
from navigation.position import Position
from navigation.waypoint import Waypoint
from numeric_validation import is_finite_number
from telemetry.flight_observation import PositionSnapshot


class NavigationDataExpired(ValueError):
    """A previously received report is older than the caller's age limit."""


def position_from_report(
    report: SafetyReport,
    max_age_s: float,
    *,
    expected_system: int,
    expected_component: int,
    now: float | None = None,
) -> Position:
    """Return an independent Position preserving the snapshot's receipt timestamp.

    Reject unavailable/error reports. This checks local receipt age only. A
    caller using runtime supervision must also honor its receipt_current and
    intervention flags; an old report does not encode cancellation/shutdown.
    """
    for value in (expected_system, expected_component):
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or not 1 <= value <= 255
        ):
            raise ValueError("Invalid expected source identity.")
    if (
        isinstance(max_age_s, bool)
        or not isinstance(max_age_s, (int, float))
        or not is_finite_number(max_age_s)
        or max_age_s <= 0
    ):
        raise ValueError("Maximum age must be finite and positive.")
    current = time.monotonic() if now is None else now
    if (
        isinstance(current, bool)
        or not isinstance(current, (int, float))
        or not is_finite_number(current)
        or current < 0
    ):
        raise ValueError("Invalid monotonic time.")
    if (
        not isinstance(report, SafetyReport)
        or report.operator_intervention_required is not False
        or report.events != (SafetyEvent.RECEIPT_HEALTHY,)
    ):
        raise ValueError("Navigation requires an available receipt-valid report.")
    observation = report.observation
    if observation is None or observation.invalid_messages:
        raise ValueError("Navigation observation is missing or invalid.")
    snapshot = observation.position
    if snapshot is None:
        raise ValueError("Validated navigation position is unavailable.")
    if not isinstance(snapshot, PositionSnapshot):
        raise TypeError("Invalid navigation snapshot type.")
    if (snapshot.system_id, snapshot.component_id) != (
        expected_system,
        expected_component,
    ):
        raise ValueError("Unexpected navigation source.")
    if (
        observation.position_received_at != snapshot.received_at
        or observation.relative_altitude != snapshot.relative_altitude_m
    ):
        raise ValueError("Inconsistent navigation snapshot.")
    for received in (
        report.observed_at,
        observation.heartbeat_received_at,
        observation.position_received_at,
    ):
        if (
            isinstance(received, bool)
            or not isinstance(received, (int, float))
            or not is_finite_number(received)
            or current < received
        ):
            raise ValueError("Navigation report has invalid timing.")
        if current - received > max_age_s:
            raise NavigationDataExpired("Navigation report has expired.")
    heartbeat_received = observation.heartbeat_received_at
    if heartbeat_received is None:
        raise ValueError("Heartbeat receipt time is missing.")
    if report.observed_at < max(snapshot.received_at, heartbeat_received):
        raise ValueError("Report predates its telemetry.")
    position = Position(
        snapshot.latitude, snapshot.longitude, snapshot.relative_altitude_m
    )
    # Position's legacy constructor samples the clock. Replace that value with
    # the actual immutable snapshot receipt time before exposing the object.
    position.received_at = snapshot.received_at
    return position


def has_reached_waypoint_from_report(
    report: SafetyReport,
    target: Waypoint,
    horizontal_tolerance_m: float,
    altitude_tolerance_m: float,
    max_age_s: float,
    *,
    expected_system: int,
    expected_component: int,
    now: float | None = None,
) -> bool:
    """Evaluate one report without I/O, state changes, or stable-arrival claims."""
    position = position_from_report(
        report,
        max_age_s,
        expected_system=expected_system,
        expected_component=expected_component,
        now=now,
    )
    return has_reached_waypoint(
        position.latitude,
        position.longitude,
        position.relative_altitude_m,
        target,
        horizontal_tolerance_m,
        altitude_tolerance_m,
    )
