from navigation.coordinate_validation import validate_coordinates
from numeric_validation import is_finite_number


def _validate_values(
    latitude: float, longitude: float, relative_altitude_m: float
) -> None:
    """Share construction and consumption rules without changing input values."""
    validate_coordinates(latitude, longitude)
    if isinstance(relative_altitude_m, bool) or not isinstance(
        relative_altitude_m, (int, float)
    ):
        raise TypeError("Relative altitude must be a number.")
    if not is_finite_number(relative_altitude_m) or relative_altitude_m <= 0:
        raise ValueError("Relative altitude must be finite and positive.")


class Waypoint:
    """Represents a flight target with latitude and longitude in degrees.

    relative_altitude_m is the target altitude in meters relative to home,
    not the distance above the terrain beneath the target.

    This initial model accepts only finite, positive relative altitudes.
    The positive-altitude restriction is specific to this initial model.

    Creating a waypoint does not send a flight command.
    """

    def __init__(
        self, latitude: float, longitude: float, relative_altitude_m: float
    ) -> None:
        _validate_values(latitude, longitude, relative_altitude_m)

        # Store coordinates in degrees and altitude in meters above home.
        self.latitude = latitude
        self.longitude = longitude
        self.relative_altitude_m = relative_altitude_m


def validated_waypoint_values(target: Waypoint) -> tuple[float, float, float]:
    """Capture and revalidate a mutable target before consuming its values.

    This preserves object identity; it does not make concurrent multi-field
    mutations atomic. Consumers must calculate with these captured values.
    """
    if not isinstance(target, Waypoint):
        raise TypeError("Target must be a Waypoint object.")
    try:
        values = (target.latitude, target.longitude, target.relative_altitude_m)
    except AttributeError as error:
        raise ValueError("Waypoint fields are missing.") from error
    _validate_values(*values)
    return values
