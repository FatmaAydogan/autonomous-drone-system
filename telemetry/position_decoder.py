from navigation.position import Position


def decode_position(message, expected_system, expected_component):
    """Converts a position message from the expected source into Position."""
    # Ignore missing messages and unrelated message types.
    if message is None:
        return None

    if message.get_type() != "GLOBAL_POSITION_INT":
        return None

    # Ignore messages from other systems or components.
    if message.get_srcSystem() != expected_system:
        return None

    if message.get_srcComponent() != expected_component:
        return None

    # Read and validate each required field before converting it.
    raw_fields = {}
    for field_name in ("lat", "lon", "relative_alt"):
        try:
            value = getattr(message, field_name)
        except AttributeError as error:
            raise TypeError(f"Missing required field: {field_name}") from error

        # Python treats booleans as integers, so reject them explicitly.
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{field_name} must be an integer.")

        raw_fields[field_name] = value

    # Convert the validated values to degrees and metres.
    latitude = raw_fields["lat"] / 1e7
    longitude = raw_fields["lon"] / 1e7
    relative_altitude_m = raw_fields["relative_alt"] / 1000.0

    return Position(latitude, longitude, relative_altitude_m)