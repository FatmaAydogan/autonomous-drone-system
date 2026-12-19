"""Standalone blocking utility; never called by cooperative mission monitoring.

A caller must exclusively own its connection. This helper neither authorizes
flight nor supplies a recovery policy when arrival times out.
"""

import time
from typing import Any

from navigation.arrival import has_reached_waypoint_with_fresh_position
from navigation.waypoint import Waypoint, validated_waypoint_values
from numeric_validation import is_finite_number
from telemetry.position_reader import read_position


def wait_until_waypoint_reached(
    connection: Any,
    target: Waypoint,
    horizontal_tolerance_m: float,
    altitude_tolerance_m: float,
    max_age_s: float,
    timeout: float = 30.0,
) -> bool:
    """Waits for a fresh position within both waypoint tolerances.

    Current and target altitudes must use the same home reference.
    This function does not send flight commands or require stable arrival.
    """
    # Require an existing connection.
    if connection is None:
        raise RuntimeError("Drone is not connected.")

    # Require a Waypoint object as the target.
    if not isinstance(target, Waypoint):
        raise TypeError("Target must be a Waypoint object.")
    validated_waypoint_values(target)

    # Validate tolerances in meters and time limits in seconds.
    for name, value in (
        ("Horizontal tolerance", horizontal_tolerance_m),
        ("Altitude tolerance", altitude_tolerance_m),
        ("Maximum position age", max_age_s),
        ("Timeout", timeout),
    ):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError(f"{name} must be a number.")

        if not is_finite_number(value) or value <= 0:
            raise ValueError(f"{name} must be finite and positive.")

    # Start the total waiting period after validating the inputs.
    started_at = time.monotonic()
    if not is_finite_number(started_at):
        raise ValueError("Invalid monotonic clock.")
    deadline = started_at + timeout
    if not is_finite_number(deadline):
        raise ValueError("Timeout deadline must be finite.")

    while True:
        # Stop when the overall arrival deadline has expired.
        current = time.monotonic()
        if not is_finite_number(current):
            raise ValueError("Invalid monotonic clock.")
        remaining_time = deadline - current

        if remaining_time <= 0:
            raise TimeoutError("Waypoint arrival was not confirmed in time.")

        try:
            # Read in short intervals within the remaining total time.
            position = read_position(
                connection,
                timeout=min(1.0, remaining_time),
            )
        except TimeoutError:
            # A short read timeout does not end the overall waiting period.
            continue

        # Do not accept a result after the overall deadline.
        completed_at = time.monotonic()
        if not is_finite_number(completed_at):
            raise ValueError("Invalid monotonic clock.")
        if completed_at >= deadline:
            raise TimeoutError("Waypoint arrival was not confirmed in time.")

        # Require both a fresh position and proximity to the target.
        if has_reached_waypoint_with_fresh_position(
            position=position,
            target=target,
            horizontal_tolerance_m=horizontal_tolerance_m,
            altitude_tolerance_m=altitude_tolerance_m,
            max_age_s=max_age_s,
        ):
            return True
