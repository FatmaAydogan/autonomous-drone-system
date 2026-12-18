def validate_latitude(latitude: float) -> None:
    # reject non-numeric values and booleans.
    if isinstance(latitude, bool) or not isinstance(latitude, (int, float)):
        raise TypeError("Latitude must be a number.")

    # Latitude must be between -90 and +90, including both limits.
    if not (-90 <= latitude <= 90):
        raise ValueError("Latitude must be between -90 and +90 degrees.")


def validate_longitude(longitude: float) -> None:
    # reject non-numeric values and booleans.
    if isinstance(longitude, bool) or not isinstance(longitude, (int, float)):
        raise TypeError("Longitude must be a number.")

    # Longitude must be between -180 and +180, including both limits.
    if not (-180 <= longitude <= 180):
        raise ValueError("Longitude must be between -180 and 180 degrees.")


def validate_coordinates(latitude: float, longitude: float) -> None:
    # Validate both parts of the target coordinates.
    validate_latitude(latitude)
    validate_longitude(longitude)
