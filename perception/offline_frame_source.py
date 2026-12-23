import time
from pathlib import Path

from perception.camera_frame_status import ExampleFrame
from perception.demo_ppm import validate_demo_ppm
DEFAULT_MAX_IMAGE_BYTES = 5 * 1024 * 1024

def read_frame_from_file(
    image_path: Path,
    *,
    validate_ppm: bool = False,
    validate_png_jpeg: bool = False,
    max_bytes: int = DEFAULT_MAX_IMAGE_BYTES,
) -> ExampleFrame:
    """Read a bounded local file and record its receipt time."""
    if validate_ppm and validate_png_jpeg:
        raise ValueError("Choose only one image validation mode.")
    if type(max_bytes) is not int or max_bytes <= 0:
        raise ValueError("Image byte limit must be a positive integer.")

    with image_path.open("rb") as image_file:
        image_data = image_file.read(max_bytes + 1)
        received_at = time.monotonic()
    if not image_data:
        raise ValueError("Image file is empty.")
    if len(image_data) > max_bytes:
        raise ValueError(f"Image exceeds the {max_bytes}-byte limit.")

    dimensions = None
    if validate_ppm:
        dimensions = validate_demo_ppm(image_data)
    elif validate_png_jpeg:
        from perception.png_jpeg import read_png_jpeg_dimensions

        dimensions = read_png_jpeg_dimensions(image_data)
    return ExampleFrame(
        image_data=image_data,
        received_at=received_at,
        dimensions=dimensions,
    )