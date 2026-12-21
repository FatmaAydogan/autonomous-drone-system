def validate_demo_ppm(data: bytes) -> tuple[int, int]:
    """Validate a plain RGB PPM image and return its width and height."""
    fields = data.split()

    if len(fields) < 4 or fields[0] != b"P3":
        raise ValueError("Expected a P3 PPM image.")

    try:
        width, height, max_value = map(int, fields[1:4])
    except ValueError as error:
        raise ValueError("Invalid PPM header.") from error

    if width <= 0 or height <= 0 or max_value != 255:
        raise ValueError("Expected positive dimensions and a color maximum of 255.")

    colors = fields[4:]
    if len(colors) != width * height * 3:
        raise ValueError("Incorrect number of color values.")

    for color in colors:
        if not color.isdigit() or int(color) > max_value:
            raise ValueError("Color values must be integers from 0 to 255.")
    return width, height