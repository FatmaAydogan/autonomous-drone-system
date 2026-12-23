from pathlib import Path

import cv2
import numpy as np
from numpy.typing import NDArray


def read_first_video_frame(video_path: Path) -> NDArray[np.uint8]:
    """Read the first decoded BGR frame from a local video file."""
    if not video_path.is_file():
        raise FileNotFoundError(f"Video file not found: {video_path}")

    capture = cv2.VideoCapture(str(video_path))
    try:
        if not capture.isOpened():
            raise ValueError("Could not open the video file.")

        success, frame = capture.read()
        if not success or frame is None:
            raise ValueError("Could not read the first video frame.")

        return frame
    finally:
        capture.release()