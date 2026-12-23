import argparse
from pathlib import Path

from perception.offline_video_source import read_first_video_frame


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Read the first frame from a local video file."
    )
    parser.add_argument("video_path", type=Path, help="Path to a local video.")
    args = parser.parse_args(argv)

    try:
        frame = read_first_video_frame(args.video_path)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Video check failed: {error}\n")

    height, width = frame.shape[:2]
    print(f"Frame size: {width} x {height}")
    print(f"Pixel data type: {frame.dtype}")


if __name__ == "__main__":
    main()