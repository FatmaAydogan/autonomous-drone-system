from dataclasses import replace
from unittest.mock import Mock

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from perception.aruco_pose import estimate_square_pose_candidates
from perception.aruco_target import ArucoTarget
from perception.camera_calibration import CameraCalibration


@pytest.fixture
def scene():
    calibration = CameraCalibration(
        camera_id="synthetic-camera",
        calibration_id="synthetic-test",
        image_width=640,
        image_height=480,
        camera_matrix=(
            (500.0, 0.0, 319.5),
            (0.0, 500.0, 239.5),
            (0.0, 0.0, 1.0),
        ),
        distortion_coefficients=(0.0,) * 5,
    )
    length = 0.12
    half = length / 2
    points = np.array(
        [
            [-half, half, 0],
            [half, half, 0],
            [half, -half, 0],
            [-half, -half, 0],
        ],
        dtype=np.float64,
    )
    rotation = np.array([2.8, 0.2, -0.1], dtype=np.float64)
    translation = np.array([0.03, -0.02, 1.2], dtype=np.float64)
    projected, _ = cv2.projectPoints(
        points,
        rotation,
        translation,
        np.array(calibration.camera_matrix, dtype=np.float64),
        np.array(calibration.distortion_coefficients, dtype=np.float64),
    )
    target = ArucoTarget(
        marker_id=7,
        corners_px=tuple(
            (float(x), float(y))
            for x, y in projected.reshape(4, 2)
        ),
    )
    return calibration, target, rotation, translation


def estimate(scene, **changes):
    calibration, target, _, _ = scene
    options = {
        "calibration": calibration,
        "marker_length_m": 0.12,
        "image_width": 640,
        "image_height": 480,
    }
    options.update(changes)
    return estimate_square_pose_candidates(target, **options)


def test_recovers_known_pose_and_retains_multiple_candidates(scene):
    calibration, target, expected_rotation, expected_translation = scene
    original_corners = target.corners_px
    original_matrix = calibration.camera_matrix

    candidates = estimate(scene)

    assert len(candidates) == 2
    expected_matrix, _ = cv2.Rodrigues(expected_rotation)
    matches = []
    for candidate in candidates:
        actual_matrix, _ = cv2.Rodrigues(
            np.array(candidate.rotation_vector, dtype=np.float64)
        )
        matches.append(
            np.allclose(
                candidate.translation_m,
                expected_translation,
                atol=1e-5,
                rtol=0,
            )
            and np.allclose(
                actual_matrix, expected_matrix, atol=1e-5, rtol=0
            )
        )
        assert candidate.translation_m[2] > 0
        assert np.isfinite(candidate.reprojection_rmse_px)

    assert any(matches)
    assert min(item.reprojection_rmse_px for item in candidates) < 1e-5
    assert target.corners_px is original_corners
    assert calibration.camera_matrix is original_matrix


def test_wrong_marker_size_changes_scale_without_revealing_the_mistake(scene):
    _, _, _, expected_translation = scene

    candidates = estimate(scene, marker_length_m=0.24)

    assert any(
        np.allclose(
            candidate.translation_m,
            2 * expected_translation,
            atol=1e-5,
            rtol=0,
        )
        for candidate in candidates
    )
    assert min(item.reprojection_rmse_px for item in candidates) < 1e-5


@pytest.mark.parametrize(
    "length",
    [True, 0, -0.1, "0.12", None, float("nan"), float("inf"), 10**1000],
)
def test_invalid_marker_length_is_rejected(scene, length):
    with pytest.raises(ValueError, match="Marker length"):
        estimate(scene, marker_length_m=length)


def test_size_mismatch_is_rejected_before_solver(scene, monkeypatch):
    solver = Mock()
    monkeypatch.setattr(cv2, "solvePnPGeneric", solver)

    with pytest.raises(ValueError, match="does not match"):
        estimate(scene, image_width=320, image_height=240)

    solver.assert_not_called()


@pytest.mark.parametrize(
    "corners",
    [
        ((10, 10), (20, 20), (30, 30), (40, 40)),
        ((10, 10), (50, 50), (50, 10), (10, 50)),
        ((10, 10), (10, 10), (50, 50), (10, 50)),
        ((-1, 10), (50, 10), (50, 50), (10, 50)),
        ((float("nan"), 10), (50, 10), (50, 50), (10, 50)),
        ((True, 10), (50, 10), (50, 50), (10, 50)),
        ((10, 10), (50, 10), (50, 50)),
    ],
)
def test_invalid_corners_are_rejected_before_solver(
    scene, monkeypatch, corners
):
    calibration, target, _, _ = scene
    solver = Mock()
    monkeypatch.setattr(cv2, "solvePnPGeneric", solver)

    with pytest.raises(ValueError):
        estimate_square_pose_candidates(
            replace(target, corners_px=corners),
            calibration=calibration,
            marker_length_m=0.12,
            image_width=640,
            image_height=480,
        )

    solver.assert_not_called()


@pytest.mark.parametrize(
    ("rotation", "translation"),
    [
        ([float("nan"), 0, 0], [0, 0, 1]),
        ([0, 0, 0], [0, 0, -1]),
    ],
)
def test_invalid_solver_candidates_are_not_returned(
    scene, monkeypatch, rotation, translation
):
    monkeypatch.setattr(
        cv2,
        "solvePnPGeneric",
        Mock(return_value=(
            1,
            (np.array(rotation, dtype=np.float64).reshape(3, 1),),
            (np.array(translation, dtype=np.float64).reshape(3, 1),),
            None,
        )),
    )

    with pytest.raises(ValueError, match="No finite positive-depth"):
        estimate(scene)


def test_no_solver_solution_is_reported_explicitly(scene, monkeypatch):
    monkeypatch.setattr(
        cv2,
        "solvePnPGeneric",
        Mock(return_value=(0, (), (), None)),
    )

    with pytest.raises(ValueError, match="No square-marker pose solution"):
        estimate(scene)

def test_rendered_marker_detection_to_pose():
    from perception.aruco_target import find_aruco_target

    # Synthetic geometry only; tolerances below are test-specific.
    calibration = CameraCalibration(
        camera_id="synthetic-render",
        calibration_id="synthetic-render-test",
        image_width=640,
        image_height=480,
        camera_matrix=(
            (500.0, 0.0, 319.5),
            (0.0, 500.0, 239.5),
            (0.0, 0.0, 1.0),
        ),
        distortion_coefficients=(0.0,) * 5,
    )
    length = 0.24
    half = length / 2
    object_points = np.array(
        [
            [-half, half, 0],
            [half, half, 0],
            [half, -half, 0],
            [-half, -half, 0],
        ],
        dtype=np.float64,
    )
    expected_rotation = np.array([2.8, 0.2, -0.1], dtype=np.float64)
    expected_translation = np.array([0.03, -0.02, 0.8], dtype=np.float64)

    projected, _ = cv2.projectPoints(
        object_points,
        expected_rotation,
        expected_translation,
        np.array(calibration.camera_matrix, dtype=np.float64),
        np.zeros(5, dtype=np.float64),
    )

    dictionary = cv2.aruco.getPredefinedDictionary(
        cv2.aruco.DICT_4X4_50
    )
    marker = cv2.aruco.generateImageMarker(dictionary, 7, 200)
    source_corners = np.array(
        [(0, 0), (199, 0), (199, 199), (0, 199)],
        dtype=np.float32,
    )
    transform = cv2.getPerspectiveTransform(
        source_corners,
        projected.reshape(4, 2).astype(np.float32),
    )
    gray = cv2.warpPerspective(
        marker,
        transform,
        (640, 480),
        flags=cv2.INTER_NEAREST,
        borderValue=255,
    )
    pixels = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)

    target = find_aruco_target(pixels, expected_id=7)
    assert target is not None

    candidates = estimate_square_pose_candidates(
        target,
        calibration=calibration,
        marker_length_m=length,
        image_width=640,
        image_height=480,
    )

    expected_matrix, _ = cv2.Rodrigues(expected_rotation)
    recovered = False
    for candidate in candidates:
        actual_matrix, _ = cv2.Rodrigues(
            np.array(candidate.rotation_vector, dtype=np.float64)
        )
        if (
            np.allclose(
                candidate.translation_m,
                expected_translation,
                atol=0.01,
                rtol=0,
            )
            and np.allclose(
                actual_matrix,
                expected_matrix,
                atol=0.1,
                rtol=0,
            )
            and candidate.reprojection_rmse_px < 1.0
        ):
            recovered = True

    assert recovered, (
        "No candidate recovered the rendered synthetic pose "
        "within the test-specific tolerances."
    )
@pytest.mark.parametrize(
    "coefficients",
    [
        (0.08, -0.03, 0.001, -0.002),
        (0.08, -0.03, 0.001, -0.002, 0.01),
        (0.08, -0.03, 0.001, -0.002, 0.01, 0.001, -0.002, 0.001),
        (
            0.08, -0.03, 0.001, -0.002, 0.01,
            0.001, -0.002, 0.001,
            0.0001, -0.0001, 0.0002, -0.0002,
        ),
        (
            0.08, -0.03, 0.001, -0.002, 0.01,
            0.001, -0.002, 0.001,
            0.0001, -0.0001, 0.0002, -0.0002,
            0.01, -0.015,
        ),
    ],
)
def test_recovers_synthetic_pose_with_nonzero_distortion(scene, coefficients):
    calibration, _, expected_rotation, expected_translation = scene
    calibration = replace(
        calibration,
        distortion_coefficients=coefficients,
    )

    half = 0.12 / 2
    object_points = np.array(
        [
            [-half, half, 0],
            [half, half, 0],
            [half, -half, 0],
            [-half, -half, 0],
        ],
        dtype=np.float64,
    )
    projected, _ = cv2.projectPoints(
        object_points,
        expected_rotation,
        expected_translation,
        np.array(calibration.camera_matrix, dtype=np.float64),
        np.array(coefficients, dtype=np.float64),
    )
    target = ArucoTarget(
        marker_id=7,
        corners_px=tuple(
            (float(x), float(y))
            for x, y in projected.reshape(4, 2)
        ),
    )

    candidates = estimate_square_pose_candidates(
        target,
        calibration=calibration,
        marker_length_m=0.12,
        image_width=640,
        image_height=480,
    )

    expected_matrix, _ = cv2.Rodrigues(expected_rotation)
    recovered = False
    for candidate in candidates:
        actual_matrix, _ = cv2.Rodrigues(
            np.array(candidate.rotation_vector, dtype=np.float64)
        )
        if (
            np.allclose(
                candidate.translation_m,
                expected_translation,
                atol=1e-5,
                rtol=0,
            )
            and np.allclose(
                actual_matrix,
                expected_matrix,
                atol=1e-5,
                rtol=0,
            )
            and candidate.reprojection_rmse_px < 1e-4
        ):
            recovered = True

    assert recovered, "Known pose was not recovered with declared distortion."