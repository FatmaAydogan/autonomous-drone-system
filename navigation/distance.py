import math

from navigation.coordinate_validation import validate_coordinates

# Mean Earth radius in meters for the spherical distance calculation.
EARTH_RADIUS_M = 6_371_000.0


def horizontal_distance_m(
    latitude1: float, longitude1: float, latitude2: float, longitude2: float
) -> float:
    """Returns the approximate surface distance in meters."""
    # Validate both positions before calculating the distance.
    validate_coordinates(latitude1, longitude1)
    validate_coordinates(latitude2, longitude2)

    # Convert latitude angles and coordinate differences to radians.
    lat1_rad = math.radians(latitude1)
    lat2_rad = math.radians(latitude2)
    delta_lat_rad = math.radians(latitude2 - latitude1)
    delta_lon_rad = math.radians(longitude2 - longitude1)

    # Calculate the haversine value from both positions.
    haversine_value = (
        math.sin(delta_lat_rad / 2) ** 2
        + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(delta_lon_rad / 2) ** 2
    )

    # Limit floating-point rounding errors to the valid range.
    haversine_value = max(0.0, min(1.0, haversine_value))

    # Convert the central angle to a surface distance in meters.
    central_angle = 2 * math.atan2(
        math.sqrt(haversine_value), math.sqrt(1.0 - haversine_value)
    )

    return EARTH_RADIUS_M * central_angle
