"""Detect a declared ArUco target in image pixels; no landing authority."""

from dataclasses import dataclass

import cv2
import numpy as np
from numpy.typing import NDArray


@dataclass(frozen=True)
class ArucoTarget:
    """Image coordinates only; no distance, pose or freshness claim."""

    marker_id: int
    corners_px: tuple[
        tuple[float, float],
        tuple[float, float],
        tuple[float, float],
        tuple[float, float],
    ]

    @property
    def center_px(self) -> tuple[float, float]:
        """Return the projected marker center using its corner homography."""
        canonical = np.array(
            [(0, 0), (1, 0), (1, 1), (0, 1)],
            dtype=np.float32,
        )
        corners = np.array(self.corners_px, dtype=np.float32)
        transform = cv2.getPerspectiveTransform(canonical, corners)
        center = cv2.perspectiveTransform(
            np.array([[[0.5, 0.5]]], dtype=np.float32),
            transform,
        )[0, 0]
        return float(center[0]), float(center[1])

    def image_center_offset_px(
        self, *, width: int, height: int
    ) -> tuple[float, float]:
        """Return target-minus-image-center offsets in pixels.

        Positive x means right; positive y means down.
        This is an image-space measurement, not a vehicle movement command.
        """
        for name, value in (("width", width), ("height", height)):
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"Image {name} must be an integer.")
            if value <= 0:
                raise ValueError(f"Image {name} must be positive.")

        x, y = self.center_px
        if not (0 <= x <= width - 1 and 0 <= y <= height - 1):
            raise ValueError("Target center is outside the image.")

        return (
            x - (width - 1) / 2,
            y - (height - 1) / 2,
        )


def find_aruco_target(
    pixels: NDArray[np.uint8],
    *,
    expected_id: int,
) -> ArucoTarget | None:
    """Find one expected marker from DICT_4X4_50 in a uint8 BGR image.

    Other IDs are ignored. Duplicate expected IDs are ambiguous and rejected.
    Input pixels remain unchanged. Callers must assess frame freshness.
    """
    if isinstance(expected_id, bool) or not isinstance(expected_id, int):
        raise TypeError("Expected marker ID must be an integer.")
    if not 0 <= expected_id < 50:
        raise ValueError("Expected marker ID must be between 0 and 49.")

    if not isinstance(pixels, np.ndarray):
        raise TypeError("Pixels must be a NumPy array.")
    if (
        pixels.dtype != np.uint8
        or pixels.ndim != 3
        or pixels.shape[2] != 3
        or pixels.shape[0] == 0
        or pixels.shape[1] == 0
    ):
        raise ValueError("Expected a nonempty uint8 BGR image.")

    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    detector = cv2.aruco.ArucoDetector(dictionary)
    gray = cv2.cvtColor(pixels, cv2.COLOR_BGR2GRAY)
    corners, ids, _ = detector.detectMarkers(gray)

    if ids is None:
        return None

    matches = np.flatnonzero(ids.reshape(-1) == expected_id)
    if len(matches) == 0:
        return None
    if len(matches) > 1:
        raise ValueError("Multiple markers have the expected ID.")

    points = corners[int(matches[0])].reshape(4, 2)
    return ArucoTarget(
        marker_id=expected_id,
        corners_px=tuple(
            (float(point[0]), float(point[1])) for point in points
        ),
    )