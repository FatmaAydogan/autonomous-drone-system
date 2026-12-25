from io import BytesIO

MAX_IMAGE_PIXELS = 16_000_000


def read_png_jpeg_dimensions(data: bytes) -> tuple[int, int]:
    """Decode a PNG or JPEG image and return its width and height."""
    try:
        from PIL import Image, UnidentifiedImageError
    except ImportError as error:
        raise ValueError(
            "PNG/JPEG validation requires Pillow. "
            "Install it in the active Python environment: python3 -m pip install Pillow"
        ) from error

    try:
        with Image.open(BytesIO(data), formats=("PNG", "JPEG")) as image:
            width, height = image.size
            if width * height > MAX_IMAGE_PIXELS:
                raise ValueError("Image exceeds the 16000000-pixel limit.")

            if image.format == "PNG":
                image.verify()
                with Image.open(BytesIO(data), formats=("PNG",)) as decoded:
                    decoded.load()
            else:
                image.load()
            return width, height
    except (UnidentifiedImageError, OSError, SyntaxError,
            Image.DecompressionBombError) as error:
        raise ValueError("Expected a valid PNG or JPEG image.") from error