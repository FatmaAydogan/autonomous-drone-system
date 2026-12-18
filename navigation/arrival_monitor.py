import math
import time

from navigation.arrival import has_reached_waypoint_with_fresh_position
from navigation.waypoint import Waypoint
from telemetry.position_reader import read_position

def wait_until_waypoint_reached(
    connection,
    target,
    horizontal_tolerance_m,
    altitude_tolerance_m,
    max_age_s,
    timeout=30.0,
):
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
    
        # Validate tolerances in meters and time limits in seconds.
    for name, value in (
        ("Horizontal tolerance", horizontal_tolerance_m),
        ("Altitude tolerance", altitude_tolerance_m),
        ("Maximum position age", max_age_s),
        ("Timeout", timeout),
    ):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError(f"{name} must be a number.")

        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be finite and positive.")

    # Start the total waiting period after validating the inputs.
    deadline = time.monotonic() + timeout

    while True:
        # Stop when the overall arrival deadline has expired.
        remaining_time = deadline - time.monotonic()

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
        if time.monotonic() >= deadline:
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

