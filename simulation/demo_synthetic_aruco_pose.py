"""Demonstrate pose candidates using entirely synthetic geometry."""

import cv2
import numpy as np

from perception.aruco_pose import estimate_square_pose_candidates
from perception.aruco_target import ArucoTarget
from perception.camera_calibration import CameraCalibration


def main() -> None:
    calibration = CameraCalibration(
        camera_id="synthetic-camera",
        calibration_id="synthetic-demo",
        image_width=640,
        image_height=480,
        camera_matrix=(
            (500.0, 0.0, 319.5),
            (0.0, 500.0, 239.5),
            (0.0, 0.0, 1.0),
        ),
        distortion_coefficients=(0.0,) * 5,
    )
    marker_length_m = 0.12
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
    expected_rotation = np.array([2.8, 0.2, -0.1], dtype=np.float64)
    expected_translation = np.array([0.03, -0.02, 1.2], dtype=np.float64)

    image_points, _ = cv2.projectPoints(
        object_points,
        expected_rotation,
        expected_translation,
        np.array(calibration.camera_matrix, dtype=np.float64),
        np.array(calibration.distortion_coefficients, dtype=np.float64),
    )
    target = ArucoTarget(
        marker_id=7,
        corners_px=tuple(
            (float(x), float(y))
            for x, y in image_points.reshape(4, 2)
        ),
    )
    candidates = estimate_square_pose_candidates(
        target,
        calibration=calibration,
        marker_length_m=marker_length_m,
        image_width=640,
        image_height=480,
    )

    print("SYNTHETIC EXPERIMENT — no camera measurement.")
    print("Input: mathematically projected corners, not detected image pixels.")
    print("Camera axes: x right, y down, z forward.")
    print("Expected translation (m): x=0.030000, y=-0.020000, z=1.200000")
    print(f"Candidate count: {len(candidates)}")

    for index, candidate in enumerate(candidates, start=1):
        x, y, z = candidate.translation_m
        print(
            f"Candidate {index} | "
            f"Translation (m): x={x:.6f}, y={y:.6f}, z={z:.6f} | "
            f"Reprojection RMSE: {candidate.reprojection_rmse_px:.8f} px"
        )

    print("No candidate is selected as a verified physical pose.")
    print("No camera, transport or flight commands are used.")


if __name__ == "__main__":
    main()