"""Check declared calibration against one decoded local video frame."""

import argparse
from pathlib import Path

import cv2

from perception.camera_calibration import load_camera_calibration
from perception.offline_video_source import read_first_video_frame


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Check calibration identity and dimensions against "
            "the first decoded video frame."
        )
    )
    parser.add_argument("calibration_path", type=Path)
    parser.add_argument("video_path", type=Path)
    parser.add_argument(
        "--camera-id",
        required=True,
        help="Caller-declared expected camera identity.",
    )
    args = parser.parse_args(argv)

    if not args.camera_id.strip():
        parser.error("--camera-id must not be empty.")

    try:
        calibration = load_camera_calibration(args.calibration_path)
        if calibration.camera_id != args.camera_id:
            raise ValueError("Calibration camera identity does not match.")

        pixels = read_first_video_frame(args.video_path)
        height, width = pixels.shape[:2]
        calibration.require_image_size(width=width, height=height)
    except (OSError, ValueError, TypeError, cv2.error) as error:
        parser.exit(1, f"Calibration check failed: {error}\n")

    print(f"Camera: {calibration.camera_id}")
    print(f"Calibration: {calibration.calibration_id}")
    print(f"First frame size: {width} x {height}")
    print("Declared identity and image dimensions match.")
    print("Calibration accuracy and video camera origin remain unverified.")


if __name__ == "__main__":
    main()