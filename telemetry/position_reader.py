"""Standalone blocking reader for exclusively owned connections.

Never attach this reader to MissionCoordinator's shared transport. Runtime
navigation uses DroneController observations under TelemetryOwnership instead.
This legacy API does not acquire or enforce that ownership itself.
"""

import time
from typing import Any

from navigation.position import Position
from numeric_validation import is_finite_number
from telemetry.position_decoder import decode_position


def read_position(connection: Any, timeout: float = 5.0) -> Position:
    """Reads a position from the connection's target within a time limit."""
    # Require an existing connection.
    if connection is None:
        raise RuntimeError("Drone is not connected.")

    # Reject non-numeric timeout values and booleans.
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise TypeError("Timeout must be a number.")

    # Require a finite, positive timeout in seconds.
    if not is_finite_number(timeout) or timeout <= 0:
        raise ValueError("Timeout must be finite and positive.")

    started_at = time.monotonic()
    if not is_finite_number(started_at):
        raise ValueError("Invalid monotonic clock.")
    deadline = started_at + timeout
    if not is_finite_number(deadline):
        raise ValueError("Timeout deadline must be finite.")

    while True:
        # Stop when the total waiting time has expired.
        current = time.monotonic()
        if not is_finite_number(current):
            raise ValueError("Invalid monotonic clock.")
        remaining_time = deadline - current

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
        received_at = time.monotonic()
        if not is_finite_number(received_at):
            raise ValueError("Invalid monotonic clock.")
        if received_at >= deadline:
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
