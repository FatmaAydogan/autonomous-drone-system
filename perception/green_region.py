"""Detect a synthetic green region without assigning obstacle semantics."""

import cv2
import numpy as np
from numpy.typing import NDArray


def find_green_region(
    pixels: NDArray[np.uint8],
    *,
    min_pixels: int = 100,
) -> tuple[int, int, int, int] | None:
    """Return the largest green region as (x, y, width, height).

    Input must be a nonempty uint8 BGR image. Fixed HSV thresholds are
    demo settings, not a calibrated detector. Source pixels are preserved.
    """
    if not isinstance(pixels, np.ndarray):
        raise TypeError("Pixels must be a NumPy array.")
    if pixels.dtype != np.uint8:
        raise ValueError("Pixels must use uint8 values.")
    if (
        pixels.ndim != 3
        or pixels.shape[2] != 3
        or pixels.shape[0] == 0
        or pixels.shape[1] == 0
    ):
        raise ValueError("Expected a nonempty BGR image with three channels.")
    if isinstance(min_pixels, bool) or not isinstance(min_pixels, int):
        raise TypeError("Minimum pixel count must be an integer.")
    if min_pixels <= 0:
        raise ValueError("Minimum pixel count must be positive.")

    hsv = cv2.cvtColor(pixels, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(
        hsv,
        np.array((40, 80, 80), dtype=np.uint8),
        np.array((85, 255, 255), dtype=np.uint8),
    )
    count, _, stats, _ = cv2.connectedComponentsWithStats(
        mask, connectivity=8
    )
    if count <= 1:
        return None

    # Label zero represents the background.
    label = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    if int(stats[label, cv2.CC_STAT_AREA]) < min_pixels:
        return None

    return (
        int(stats[label, cv2.CC_STAT_LEFT]),
        int(stats[label, cv2.CC_STAT_TOP]),
        int(stats[label, cv2.CC_STAT_WIDTH]),
        int(stats[label, cv2.CC_STAT_HEIGHT]),
    )