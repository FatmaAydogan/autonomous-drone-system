"""Standalone decoder; source receipt age and GPS quality are not established."""

from typing import Any

from navigation.position import Position


def decode_position(
    message: Any, expected_system: int, expected_component: int
) -> Position | None:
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

    # Capture and validate wire values before any float conversion.
    raw_fields: list[int] = []
    for field_name, low, high in (
        ("lat", -900_000_000, 900_000_000),
        ("lon", -1_800_000_000, 1_800_000_000),
        ("relative_alt", -(2**31), 2**31 - 1),
    ):
        try:
            value = getattr(message, field_name)
        except AttributeError as error:
            raise ValueError(f"Missing position field: {field_name}.") from error
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{field_name} must be an integer.")
        if not low <= value <= high:
            raise ValueError(f"{field_name} is outside its position wire range.")
        raw_fields.append(value)

    # Coordinates are degrees; relative altitude is signed home-relative metres.
    latitude = raw_fields[0] / 1e7
    longitude = raw_fields[1] / 1e7
    relative_altitude_m = raw_fields[2] / 1000.0

    # Create the position immediately after decoding the message.
    return Position(latitude, longitude, relative_altitude_m)
