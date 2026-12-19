from navigation.distance import horizontal_distance_m
from navigation.position import Position
from navigation.waypoint import Waypoint, validated_waypoint_values
from numeric_validation import is_finite_number


def has_reached_waypoint(
    latitude: float,
    longitude: float,
    relative_altitude_m: float,
    target: Waypoint,
    horizontal_tolerance_m: float,
    altitude_tolerance_m: float,
) -> bool:
    """Checks whether a position is within both target tolerances.

    Current and target altitudes must use the same home reference.
    This check does not verify telemetry freshness or stable arrival.
    """
    # Require a Waypoint object as the target.
    if not isinstance(target, Waypoint):
        raise TypeError("Target must be a Waypoint object.")
    target_latitude, target_longitude, target_altitude = validated_waypoint_values(
        target
    )

    # Reject non-numeric current altitude values and booleans.
    if isinstance(relative_altitude_m, bool) or not isinstance(
        relative_altitude_m, (int, float)
    ):
        raise TypeError("Current relative altitude must be a number.")

    # Current altitude must be finite but may be zero or negative.
    if not is_finite_number(relative_altitude_m):
        raise ValueError("Current relative altitude must be finite.")

    # Validate both distance tolerances in meters.
    for name, tolerance in (
        ("Horizontal tolerance", horizontal_tolerance_m),
        ("Altitude tolerance", altitude_tolerance_m),
    ):
        if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)):
            raise TypeError(f"{name} must be a number.")

        if not is_finite_number(tolerance) or tolerance <= 0:
            raise ValueError(f"{name} must be finite and positive.")

    # Calculate horizontal distance using validated coordinates.
    horizontal_distance = horizontal_distance_m(
        latitude,
        longitude,
        target_latitude,
        target_longitude,
    )

    # Compare altitudes measured relative to the same home reference.
    altitude_difference = abs(relative_altitude_m - target_altitude)

    # Both distances must be within their tolerances, including the limits.
    return (
        horizontal_distance <= horizontal_tolerance_m
        and altitude_difference <= altitude_tolerance_m
    )


def has_reached_waypoint_with_fresh_position(
    position: Position,
    target: Waypoint,
    horizontal_tolerance_m: float,
    altitude_tolerance_m: float,
    max_age_s: float,
) -> bool:
    """Checks target proximity only when the local position is fresh."""
    # Require a Position object as the current measurement.
    if not isinstance(position, Position):
        raise TypeError("Current position must be a Position object.")

    # Validate proximity inputs and calculate the arrival result.
    reached = has_reached_waypoint(
        latitude=position.latitude,
        longitude=position.longitude,
        relative_altitude_m=position.relative_altitude_m,
        target=target,
        horizontal_tolerance_m=horizontal_tolerance_m,
        altitude_tolerance_m=altitude_tolerance_m,
    )

    # Reject locally stale positions even when proximity is satisfied.
    return position.is_fresh(max_age_s) and reached
