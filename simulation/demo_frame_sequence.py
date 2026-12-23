import math
import argparse
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from perception.latest_frame import LatestFrame
from perception.offline_frame_source import read_frame_from_file


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Demonstrate an offline frame sequence."
    )
    parser.add_argument(
        "--missing-second",
        action="store_true",
        help="Simulate a missing second image.",
    )
    parser.add_argument("--first", type=Path, help="Path to the first image.")
    parser.add_argument("--second", type=Path, help="Path to the second image.")
    parser.add_argument(
        "--validate-png-jpeg",
        action="store_true",
        help="Validate both supplied images as PNG or JPEG instead of P3 PPM.",
    )
    parser.add_argument(
        "--max-age-s",
        type=float,
        default=2.0,
        help="Maximum frame age in seconds (default: 2.0).",
    )
    parser.add_argument(
        "--wait-s",
        type=float,
        default=2.1,
        help="Seconds to wait between reads, from 0 to 60 (default: 2.1).",
    )

    args = parser.parse_args(argv)
    if not math.isfinite(args.max_age_s) or args.max_age_s <= 0:
        parser.error("--max-age-s must be finite and positive.")

    if not math.isfinite(args.wait_s) or not 0 <= args.wait_s <= 60:
        parser.error("--wait-s must be between 0 and 60 seconds.")
    if (args.first is None) != (args.second is None):
        parser.error("--first and --second must be supplied together.")
    if args.missing_second and args.second is not None:
        parser.error("--missing-second is only for the built-in example.")
    if args.validate_png_jpeg and args.first is None:
        parser.error("--validate-png-jpeg requires --first and --second.")

    latest = LatestFrame()
    max_age_s = args.max_age_s

    with TemporaryDirectory() as folder:
        if args.first is not None and args.second is not None:
            first_path = args.first
            second_path = args.second
        else:
            first_path = Path(folder) / "first.ppm"
            second_path = Path(folder) / "second.ppm"
            first_path.write_bytes(b"P3\n1 1\n255\n255 0 0\n")
            if not args.missing_second:
                second_path.write_bytes(b"P3\n2 1\n255\n0 255 0  0 0 255\n")

        try:
            first = read_frame_from_file(
                first_path,
                validate_ppm=not args.validate_png_jpeg,
                validate_png_jpeg=args.validate_png_jpeg,
            )
        except OSError as error:
            parser.exit(1, f"Could not read first image: {error.strerror}\n")
        except ValueError as error:
            parser.exit(1, f"Invalid first image: {error}\n")

        latest.update(first)
        print(f"First frame: {first.dimensions}")
        time.sleep(args.wait_s)
        print(
            "First frame after waiting:",
            latest.status(now=time.monotonic(), max_age_s=max_age_s),
        )

        try:
            second = read_frame_from_file(
                second_path,
                validate_ppm=not args.validate_png_jpeg,
                validate_png_jpeg=args.validate_png_jpeg,
            )
        except (OSError, ValueError) as error:
            now = time.monotonic()
            if isinstance(error, FileNotFoundError):
                print("Second frame: file not found")
            else:
                print(f"Second frame: could not load image ({error})")

            print(
                "Stored frame status:",
                latest.status(now=now, max_age_s=max_age_s),
            )
            current = latest.get_fresh_frame(now=now, max_age_s=max_age_s)
            print("Fresh frame available:", current is not None)
            if not args.missing_second:
                parser.exit(1)
            return

        latest.update(second)
        current = latest.get_fresh_frame(
            now=time.monotonic(), max_age_s=max_age_s
        )
        if current is not None:
            print(f"Current frame after second read: {current.dimensions}")
        else:
            print("Current frame after second read: unavailable")


if __name__ == "__main__":
    main()