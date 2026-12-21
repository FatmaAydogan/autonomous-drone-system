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
    args = parser.parse_args(argv)

    latest = LatestFrame()
    had_error = False

    for path in args.images:
        try:
            frame = read_frame_from_file(path, validate_ppm=True)
        except (OSError, ValueError) as error:
            had_error = True
            print(f"{path.name}: skipped ({error})", file=sys.stderr)
            status = latest.status(now=time.monotonic(), max_age_s=2.0)
            print(f"Stored frame status: {status}", file=sys.stderr)
            continue

        latest.update(frame)
        now = time.monotonic()
        current = latest.get_fresh_frame(now=now, max_age_s=2.0)
        if current is None:
            print(f"{path.name}: no fresh frame")
        else:
            print(f"{path.name}: current frame {current.dimensions}")

    return 1 if had_error else 0


if __name__ == "__main__":
    raise SystemExit(main())