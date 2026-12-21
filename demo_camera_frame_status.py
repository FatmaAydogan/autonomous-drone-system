import argparse
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from camera_frame_status import ExampleFrame, classify_frame_receipt
from demo_ppm import validate_demo_ppm

def read_demo_image(image_path: Path | None) -> bytes:
    if image_path is not None:
        return image_path.read_bytes()

    with TemporaryDirectory() as folder:
        sample_path = Path(folder) / "example.ppm"
        sample_path.write_bytes(b"P3\n2 1\n255\n255 0 0  0 255 0\n")
        return sample_path.read_bytes()

def main() -> None:
    parser = argparse.ArgumentParser(description="Show frame age using an offline image.")
    parser.add_argument(
        "image_path",
        nargs="?",
        type=Path,
        help="Path to an image file. Omit it to use the built-in example.",
    )
    parser.add_argument(
        "--validate-ppm",
        action="store_true",
        help="Validate the input as a plain P3 PPM image.",
    )
    args = parser.parse_args()

    try:
        image_data = read_demo_image(args.image_path)
    except OSError as error:
        parser.exit(1, f"Could not read {args.image_path}: {error.strerror}\n")

    if args.validate_ppm:
        try:
            validate_demo_ppm(image_data)
        except ValueError as error:
            parser.exit(1, f"Invalid image: {error}\n")

    frame = ExampleFrame(image_data=image_data, received_at=time.monotonic())
    max_age_s = 2.0

    for wait_s in (0.0, max_age_s + 0.1):
        if wait_s > 0:
            time.sleep(wait_s)

        now = time.monotonic()
        age_s = now - frame.received_at
        status = frame.status(now=now, max_age_s=max_age_s)
        print(f"Age: {age_s:.3f} s | Status: {status}")

    missing_status = classify_frame_receipt(
        received_at=None, now=time.monotonic(), max_age_s=max_age_s
    )
    print(f"No frame received | Status: {missing_status}")


if __name__ == "__main__":
    main()