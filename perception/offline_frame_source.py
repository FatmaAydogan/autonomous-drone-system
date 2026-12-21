import time
from pathlib import Path

from perception.camera_frame_status import ExampleFrame
from perception.demo_ppm import validate_demo_ppm


def read_frame_from_file(
    image_path: Path, *, validate_ppm: bool = False
) -> ExampleFrame:
    """Read a local file and record when its bytes became available."""
    image_data = image_path.read_bytes()
    received_at = time.monotonic()

    dimensions = validate_demo_ppm(image_data) if validate_ppm else None

    return ExampleFrame(
        image_data=image_data,
        received_at=received_at,
        dimensions=dimensions,
    )