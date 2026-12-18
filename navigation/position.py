import time

from navigation.coordinate_validation import validate_coordinates
from numeric_validation import is_finite_number


class Position:
    """Stores a position and its local reception time.

    Relative altitude is measured in meters from home.
    Reception time uses the local monotonic clock.
    """

    def __init__(
        self, latitude: float, longitude: float, relative_altitude_m: float
    ) -> None:
        # Validate coordinates before storing the position.
        validate_coordinates(latitude, longitude)

        # Reject non-numeric altitude values and booleans.
        if isinstance(relative_altitude_m, bool) or not isinstance(
            relative_altitude_m, (int, float)
        ):
            raise TypeError("Relative altitude must be a number.")

        # Measured altitude may be zero or negative but must be finite.
        if not is_finite_number(relative_altitude_m):
            raise ValueError("Relative altitude must be finite.")

        self.latitude = latitude
        self.longitude = longitude
        self.relative_altitude_m = relative_altitude_m

        # Record when this position object is created.
        self.received_at = time.monotonic()

    def is_fresh(self, max_age_s: float) -> bool:
        """Checks whether the local reception age is within the limit."""
        # Require a finite, positive age limit in seconds.
        if isinstance(max_age_s, bool) or not isinstance(max_age_s, (int, float)):
            raise TypeError("Maximum age must be a number.")

        if not is_finite_number(max_age_s) or max_age_s <= 0:
            raise ValueError("Maximum age must be finite and positive.")

        # Include positions whose age equals the limit.
        now = time.monotonic()
        received_at = getattr(self, "received_at", None)
        if (
            received_at is None
            or not is_finite_number(now)
            or not is_finite_number(received_at)
        ):
            return False
        age_s = now - received_at
        return 0.0 <= age_s <= max_age_s
