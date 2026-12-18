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
    
    # Validate raw fields before converting them to degrees and metres.
    for field_name, value in (
        ("lat", message.lat),
        ("lon", message.lon),
        ("relative_alt", message.relative_alt),
    ):
        # Python treats bool as a subclass of int, so reject it explicitly.
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{field_name} must be an integer.")
    
    # Convert scaled coordinates to degrees and altitude to meters.
    latitude = message.lat / 1e7
    longitude = message.lon / 1e7
    relative_altitude_m = message.relative_alt / 1000.0

    # Create the position immediately after decoding the message.
    return Position(latitude, longitude, relative_altitude_m)
