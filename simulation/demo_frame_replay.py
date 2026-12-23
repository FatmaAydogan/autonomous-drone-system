import math
import argparse
import sys
import time
from pathlib import Path

from perception.latest_frame import LatestFrame
from perception.offline_frame_source import read_frame_from_file


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Replay local P3 PPM images in the supplied order."
    )
    parser.add_argument("images", nargs="+", type=Path, help="P3 PPM image paths.")
    parser.add_argument(
        "--interval-s",
        type=float,
        default=0.0,
        help="Seconds to wait between files, from 0 to 60 (default: 0).",
    )
    parser.add_argument(
        "--max-age-s",
        type=float,
        default=2.0,
        help="Maximum frame age in seconds (default: 2.0).",
    )
    parser.add_argument(
        "--validate-png-jpeg",
        action="store_true",
        help="Validate supplied files as PNG or JPEG instead of P3 PPM.",
    )
    args = parser.parse_args(argv)
    if not math.isfinite(args.interval_s) or not 0 <= args.interval_s <= 60:
        parser.error("--interval-s must be between 0 and 60 seconds.")
    if not math.isfinite(args.max_age_s) or args.max_age_s <= 0:
        parser.error("--max-age-s must be finite and positive.")

    latest = LatestFrame()
    had_error = False

    for index, path in enumerate(args.images):
        if index > 0 and args.interval_s > 0:
            time.sleep(args.interval_s)
        try:
            frame = read_frame_from_file(
                path,
                validate_ppm=not args.validate_png_jpeg,
                validate_png_jpeg=args.validate_png_jpeg,
            )
        except (OSError, ValueError) as error:
            had_error = True
            print(f"{path.name}: skipped ({error})", file=sys.stderr)
            status = latest.status(now=time.monotonic(), max_age_s=args.max_age_s)
            print(f"Stored frame status: {status}", file=sys.stderr)
            continue

        latest.update(frame)
        now = time.monotonic()
        current = latest.get_fresh_frame(now=now, max_age_s=args.max_age_s)
        if current is None:
            print(f"{path.name}: no fresh frame")
        else:
            print(f"{path.name}: current frame {current.dimensions}")

    return 1 if had_error else 0


if __name__ == "__main__":
    raise SystemExit(main())