from pathlib import Path
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Literal

from perception.camera_frame_status import classify_frame_receipt

import cv2
import numpy as np
import time
from dataclasses import dataclass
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

@contextmanager
def open_video_frames(
    video_path: Path,
) -> Iterator[Iterator[NDArray[np.uint8]]]:
    """Yield decoded frames while keeping cleanup tied to the context."""
    if not video_path.is_file():
        raise FileNotFoundError(f"Video file not found: {video_path}")

    capture = cv2.VideoCapture(str(video_path))

    def frames() -> Iterator[NDArray[np.uint8]]:
        while True:
            success, frame = capture.read()
            if not success:
                return
            if frame is None:
                raise ValueError("Video reader returned an empty frame.")
            yield frame

    try:
        if not capture.isOpened():
            raise ValueError("Could not open the video file.")
        yield frames()
    finally:
        capture.release()

@dataclass(frozen=True)
class DecodedVideoFrame:
    """Pair decoded BGR pixels with their local delivery time."""

    pixels: NDArray[np.uint8]
    received_at: float

    def status(
        self, *, now: float, max_age_s: float
    ) -> Literal["available", "stale", "missing"]:
        return classify_frame_receipt(
            received_at=self.received_at,
            now=now,
            max_age_s=max_age_s,
        )

    def get_fresh_pixels(
        self, *, now: float, max_age_s: float
    ) -> NDArray[np.uint8] | None:
        """Return pixels only while the local receipt time is fresh."""
        if self.status(now=now, max_age_s=max_age_s) == "available":
            return self.pixels
        return None


@contextmanager
def open_timestamped_video_frames(
    video_path: Path,
) -> Iterator[Iterator[DecodedVideoFrame]]:
    """Yield frames with local delivery times and context-managed cleanup."""
    with open_video_frames(video_path) as frames:
        def timestamped_frames() -> Iterator[DecodedVideoFrame]:
            for pixels in frames:
                yield DecodedVideoFrame(
                    pixels=pixels,
                    received_at=time.monotonic(),
                )

        yield timestamped_frames()