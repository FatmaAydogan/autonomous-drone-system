import argparse
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from perception.camera_frame_status import ExampleFrame
from perception.latest_frame import LatestFrame
from perception.offline_frame_source import read_frame_from_file


def read_demo_frame(
    image_path: Path | None,
    *,
    validate_ppm: bool,
    validate_png_jpeg: bool = False,
) -> ExampleFrame:
    if image_path is not None:
        return read_frame_from_file(
            image_path,
            validate_ppm=validate_ppm,
            validate_png_jpeg=validate_png_jpeg,
        )

    with TemporaryDirectory() as folder:
        sample_path = Path(folder) / "example.ppm"
        sample_path.write_bytes(b"P3\n2 1\n255\n255 0 0  0 255 0\n")
        return read_frame_from_file(
            sample_path,
            validate_ppm=validate_ppm,
            validate_png_jpeg=validate_png_jpeg,
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Show frame age using an offline image."
    )
    parser.add_argument(
        "image_path",
        nargs="?",
        type=Path,
        help="Path to an image file. Omit it to use the built-in example.",
    )

    validation = parser.add_mutually_exclusive_group()
    validation.add_argument(
        "--validate-ppm",
        action="store_true",
        help="Validate the input as a plain P3 PPM image.",
    )
    validation.add_argument(
        "--validate-png-jpeg",
        action="store_true",
        help="Validate a PNG or JPEG input file.",
    )
    args = parser.parse_args()

    if args.validate_png_jpeg and args.image_path is None:
        parser.error("--validate-png-jpeg requires an image path.")

    try:
        frame = read_demo_frame(
            args.image_path,
            validate_ppm=args.validate_ppm,
            validate_png_jpeg=args.validate_png_jpeg,
        )
    except OSError as error:
        parser.exit(1, f"Could not read {args.image_path}: {error.strerror}\n")
    except ValueError as error:
        parser.exit(1, f"Invalid image: {error}\n")

    max_age_s = 2.0
    latest = LatestFrame()

    print(
        "Before storing a frame:",
        latest.status(now=time.monotonic(), max_age_s=max_age_s),
    )
    latest.update(frame)

    for wait_s in (0.0, max_age_s + 0.1):
        if wait_s > 0:
            time.sleep(wait_s)

        now = time.monotonic()
        age_s = now - frame.received_at
        status = latest.status(now=now, max_age_s=max_age_s)
        print(f"Age: {age_s:.3f} s | Status: {status}")

    try:
        refreshed_frame = read_demo_frame(
            args.image_path,
            validate_ppm=args.validate_ppm,
            validate_png_jpeg=args.validate_png_jpeg,
        )
    except (OSError, ValueError) as error:
        parser.exit(1, f"Could not refresh frame: {error}\n")

    latest.update(refreshed_frame)
    now = time.monotonic()
    age_s = now - refreshed_frame.received_at
    status = latest.status(now=now, max_age_s=max_age_s)
    print(f"After reading again | Age: {age_s:.3f} s | Status: {status}")

    fresh_frame = latest.get_fresh_frame(now=now, max_age_s=max_age_s)
    if fresh_frame is not None:
        print(f"Fresh frame bytes: {len(fresh_frame.image_data)}")
        if fresh_frame.dimensions is not None:
            width, height = fresh_frame.dimensions
            print(f"Fresh frame dimensions: {width} x {height}")


if __name__ == "__main__":
    main()