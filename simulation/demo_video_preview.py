"""Preview local video frames without sending flight commands."""

import argparse
import time
from pathlib import Path

import cv2
import numpy as np

from perception.offline_video_source import open_timestamped_video_frames


WINDOW_NAME = "Offline video preview"
MAX_AGE_S = 2.0
DISPLAY_DELAY_MS = 33


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Preview a local video with local receipt-age information."
    )
    parser.add_argument("video_path", type=Path)
    args = parser.parse_args(argv)

    count = 0
    window_created = False

    try:
        with open_timestamped_video_frames(args.video_path) as frames:
            for count, frame in enumerate(frames, start=1):
                now = time.monotonic()
                pixels = frame.get_fresh_pixels(
                    now=now,
                    max_age_s=MAX_AGE_S,
                )

                if pixels is None:
                    display = np.zeros_like(frame.pixels)
                    status = "stale | image hidden"
                else:
                    display = pixels.copy()
                    status = "available"

                lines = (
                    f"Frame {count} | Receipt status: {status}",
                    f"Local receipt age: {now - frame.received_at:.3f} s",
                    "Capture age unknown | Q or Esc: exit",
                )
                for index, text in enumerate(lines, start=1):
                    cv2.putText(
                        display,
                        text,
                        (10, 25 * index),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.5,
                        (255, 255, 255),
                        1,
                        cv2.LINE_AA,
                    )

                if not window_created:
                    cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_NORMAL)
                    window_created = True

                cv2.imshow(WINDOW_NAME, display)
                key = cv2.waitKey(DISPLAY_DELAY_MS) & 0xFF

                if key in (ord("q"), ord("Q"), 27):
                    break

                if cv2.getWindowProperty(
                    WINDOW_NAME, cv2.WND_PROP_VISIBLE
                ) < 1:
                    break

        if count == 0:
            parser.exit(1, "Video preview failed: no frames were decoded.\n")

    except (OSError, ValueError, cv2.error) as error:
        parser.exit(1, f"Video preview failed: {error}\n")
    finally:
        if window_created:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()