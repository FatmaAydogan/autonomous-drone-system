"""Pure shape/consistency checks for existing receipt observations."""

from dataclasses import replace

from numeric_validation import is_finite_number
from telemetry.flight_observation import FlightObservation, PositionSnapshot


def observation_issues(
    observation: FlightObservation, *, require_known_state: bool = False
) -> tuple[str, ...]:
    """Return deterministic field diagnostics without imposing a flight policy.

    Missing receipts/mode/armed state remain domain-level availability conditions.
    A supplied position must agree with its scalar receipt/altitude fields. This
    does not verify source age, GPS/EKF health or an authenticated source.
    """
    if not isinstance(observation, FlightObservation):
        raise TypeError("FlightObservation is required.")
    if not isinstance(require_known_state, bool):
        raise TypeError("Known-state requirement must be boolean.")
    issues: list[str] = []
    if require_known_state:
        if (
            not isinstance(observation.flight_mode, str)
            or not observation.flight_mode.strip()
        ):
            issues.append("FLIGHT_MODE")
        if not isinstance(observation.armed, bool):
            issues.append("ARMED_STATE")
    for name in ("invalid_messages", "foreign_messages"):
        value = getattr(observation, name)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            issues.append(name.upper())
    for name in ("heartbeat_received_at", "position_received_at"):
        value = getattr(observation, name)
        if value is not None and (not is_finite_number(value) or value < 0):
            issues.append(name.upper())
    if observation.position_received_at is not None and not is_finite_number(
        observation.relative_altitude
    ):
        issues.append("RELATIVE_ALTITUDE")
    snapshot = observation.position
    if snapshot is not None:
        if not isinstance(snapshot, PositionSnapshot):
            issues.append("POSITION_SNAPSHOT")
        else:
            try:
                replace(snapshot)  # Reuse the immutable snapshot's field validation.
            except (TypeError, ValueError, AttributeError):
                issues.append("POSITION_SNAPSHOT")
            if (
                snapshot.received_at != observation.position_received_at
                or snapshot.relative_altitude_m != observation.relative_altitude
            ):
                issues.append("POSITION_SNAPSHOT_INCONSISTENT")
    return tuple(issues)
