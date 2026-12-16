import math
import time

from navigation.coordinate_validation import validate_coordinates

class Position:
    """Stores a position and its local reception time.

    Relative altitude is measured in meters from home.
    Reception time uses the local monotonic clock.
    """

    def __init__(self, latitude, longitude, relative_altitude_m):
        # Validate coordinates before storing the position.
        validate_coordinates(latitude, longitude)

        # Reject non-numeric altitude values and booleans.
        if isinstance(relative_altitude_m, bool) or not isinstance(
            relative_altitude_m, (int, float)
        ):
            raise TypeError("Relative altitude must be a number.")

        # Measured altitude may be zero or negative but must be finite.
        if not math.isfinite(relative_altitude_m):
            raise ValueError("Relative altitude must be finite.")

        self.latitude = latitude
        self.longitude = longitude
        self.relative_altitude_m = relative_altitude_m

        # Record when this position object is created.
        self.received_at = time.monotonic()

    def is_fresh(self, max_age_s):
        """Checks whether the local reception age is within the limit."""
        # Require a finite, positive age limit in seconds.
        if isinstance(max_age_s, bool) or not isinstance(
            max_age_s, (int, float)
        ):
            raise TypeError("Maximum age must be a number.")

        if not math.isfinite(max_age_s) or max_age_s <= 0:
            raise ValueError("Maximum age must be finite and positive.")

        # Include positions whose age equals the limit.
        age_s = time.monotonic() - self.received_at
        return 0.0 <= age_s <= max_age_s
    