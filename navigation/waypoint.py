import math

from navigation.coordinate_validation import validate_coordinates


class Waypoint:
    """Represents a flight target with latitude and longitude in degrees.

    relative_altitude_m is the target altitude in meters relative to home,
    not the distance above the terrain beneath the target.

    This initial model accepts only finite, positive relative altitudes.
    The positive-altitude restriction is specific to this initial model.

    Creating a waypoint does not send a flight command.
    """
    
    def __init__(self, latitude, longitude, relative_altitude_m):
        # Validate latitude and longitude before storing the target.
        validate_coordinates(latitude, longitude)

        # Reject non-numeric altitude values and booleans.
        if isinstance(relative_altitude_m, bool) or not isinstance(
            relative_altitude_m, (int, float)
        ):
            raise TypeError("Relative altitude must be a number.")

        # Require a finite altitude above home for this flight target.
        if not math.isfinite(relative_altitude_m) or relative_altitude_m <= 0:
            raise ValueError("Relative altitude must be finite and positive.")

        # Store coordinates in degrees and altitude in meters above home.
        self.latitude = latitude
        self.longitude = longitude
        self.relative_altitude_m = relative_altitude_m