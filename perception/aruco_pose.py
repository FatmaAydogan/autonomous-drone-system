"""Square-marker pose candidates for offline geometric evaluation."""

from dataclasses import dataclass

import cv2
import numpy as np

from numeric_validation import is_finite_number
from perception.aruco_target import ArucoTarget
from perception.camera_calibration import CameraCalibration


@dataclass(frozen=True)
class PoseCandidate:
    """Object-to-camera transform; not a vehicle pose or flight decision.

    Camera axes: x right, y down, z forward.
    Rotation is a Rodrigues vector in radians; translation is in metres.
    Reprojection RMSE is a pixel residual, not a confidence probability.
    """

    rotation_vector: tuple[float, float, float]
    translation_m: tuple[float, float, float]
    reprojection_rmse_px: float


def estimate_square_pose_candidates(
    target: ArucoTarget,
    *,
    calibration: CameraCalibration,
    marker_length_m: float,
    image_width: int,
    image_height: int,
) -> tuple[PoseCandidate, ...]:
    """Return finite, positive-depth candidates without choosing a solution.

    Marker length is the outer black square's side length.
    Corners must retain the detector's marker-relative ordering.
    Calibration and marker dimensions are caller-declared, not verified here.
    No timestamp, operational accuracy or safe-landing claim is produced.
    """
    if not isinstance(target, ArucoTarget):
        raise TypeError("Expected an ArucoTarget.")
    if not isinstance(calibration, CameraCalibration):
        raise TypeError("Expected CameraCalibration.")
    if not is_finite_number(marker_length_m) or marker_length_m <= 0:
        raise ValueError("Marker length must be finite and positive.")

    calibration.require_image_size(
        width=image_width,
        height=image_height,
    )

    corners = target.corners_px
    if (
        not isinstance(corners, tuple)
        or len(corners) != 4
        or any(
            not isinstance(point, tuple) or len(point) != 2
            for point in corners
        )
    ):
        raise ValueError("Expected four immutable image-coordinate pairs.")
    if any(
        not is_finite_number(value)
        for point in corners
        for value in point
    ):
        raise ValueError("Corner coordinates must be finite numbers.")
    if any(
        not (0 <= x <= image_width - 1 and 0 <= y <= image_height - 1)
        for x, y in corners
    ):
        raise ValueError("Marker corners are outside the image.")

    image_points = np.array(corners, dtype=np.float64)
    contour = image_points.astype(np.float32).reshape(-1, 1, 2)
    if (
        not cv2.isContourConvex(contour)
        or cv2.contourArea(contour) <= 0
    ):
        raise ValueError("Marker corners must form a convex quadrilateral.")

    half = marker_length_m / 2
    object_points = np.array(
        [
            [-half, half, 0.0],
            [half, half, 0.0],
            [half, -half, 0.0],
            [-half, -half, 0.0],
        ],
        dtype=np.float64,
    )
    matrix = np.array(calibration.camera_matrix, dtype=np.float64)
    distortion = np.array(
        calibration.distortion_coefficients,
        dtype=np.float64,
    )

    count, rotations, translations, _ = cv2.solvePnPGeneric(
        object_points,
        image_points,
        matrix,
        distortion,
        flags=cv2.SOLVEPNP_IPPE_SQUARE,
    )
    if not count:
        raise ValueError("No square-marker pose solution was found.")

    candidates = []
    for rotation, translation in zip(rotations, translations):
        if not (
            np.isfinite(rotation).all()
            and np.isfinite(translation).all()
        ):
            continue

        rotation_matrix, _ = cv2.Rodrigues(rotation)
        camera_points = (
            rotation_matrix @ object_points.T
        ).T + translation.reshape(3)
        if not np.isfinite(camera_points).all():
            continue
        if np.any(camera_points[:, 2] <= 0):
            continue

        projected, _ = cv2.projectPoints(
            object_points,
            rotation,
            translation,
            matrix,
            distortion,
        )
        residual = projected.reshape(4, 2) - image_points
        rmse = float(np.sqrt(np.mean(np.sum(residual ** 2, axis=1))))
        if not np.isfinite(rmse):
            continue

        candidates.append(
            PoseCandidate(
                rotation_vector=tuple(
                    float(value) for value in rotation.reshape(3)
                ),
                translation_m=tuple(
                    float(value) for value in translation.reshape(3)
                ),
                reprojection_rmse_px=rmse,
            )
        )

    if not candidates:
        raise ValueError("No finite positive-depth pose candidates remain.")

    return tuple(candidates)