import math
import time

from telemetry.position_decoder import decode_position

def read_position(connection, timeout=5.0):
    """Reads a position from the connection's target within a time limit."""
    # Require an existing connection.
    if connection is None:
        raise RuntimeError("Drone is not connected.")

    # Reject non-numeric timeout values and booleans.
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise TypeError("Timeout must be a number.")

    # Require a finite, positive timeout in seconds.
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("Timeout must be finite and positive.")

    deadline = time.monotonic() + timeout

    while True:
        # Stop when the total waiting time has expired.
        remaining_time = deadline - time.monotonic()

        if remaining_time <= 0:
            raise TimeoutError(
                "No position message from the target was received in time."
            )

        # Never wait longer than the remaining time.
        message = connection.recv_match(
            type="GLOBAL_POSITION_INT",
            blocking=True,
            timeout=min(1.0, remaining_time),
        )

        # Reject a read that returns at or after the deadline.
        if time.monotonic() >= deadline:
            raise TimeoutError(
                "No position message from the target was received in time."
            )

        # Decode only messages from the expected system and component.
        position = decode_position(
            message,
            expected_system=connection.target_system,
            expected_component=connection.target_component,
        )

        if position is not None:
            return position
        