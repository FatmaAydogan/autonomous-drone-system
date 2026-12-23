import argparse
import time
from pathlib import Path

from perception.offline_video_source import open_timestamped_video_frames


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Show local delivery times of decoded video frames."
    )
    parser.add_argument("video_path", type=Path)
    parser.add_argument(
        "--max-frames",
        type=int,
        default=10,
        help="Maximum number of frames to read (default: 10).",
    )
    args = parser.parse_args(argv)

    if args.max_frames <= 0:
        parser.error("--max-frames must be a positive integer.")

    count = 0
    try:
        with open_timestamped_video_frames(args.video_path) as frames:
            for count, frame in enumerate(frames, start=1):
                height, width = frame.pixels.shape[:2]
                status = frame.status(now=time.monotonic(), max_age_s=2.0)
                print(
                    f"Frame {count} | Size: {width} x {height} | "
                    f"Local received at: {frame.received_at:.6f} s | "
                    f"Status: {status}"
                )
                if count >= args.max_frames:
                    break
    except (OSError, ValueError) as error:
        parser.exit(1, f"Video demo failed: {error}\n")

    if count == 0:
        parser.exit(1, "Video demo failed: no frames were decoded.\n")


if __name__ == "__main__":
    main()