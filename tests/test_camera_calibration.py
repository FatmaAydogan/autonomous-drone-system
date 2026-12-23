import json

from perception.camera_calibration import (
    MAX_CALIBRATION_BYTES,
    load_camera_calibration,
)
from dataclasses import FrozenInstanceError, replace

import pytest

from perception.camera_calibration import CameraCalibration


@pytest.fixture
def calibration():
    # Synthetic test parameters, not a measured camera calibration.
    return CameraCalibration(
        camera_id="synthetic-camera",
        calibration_id="test-calibration",
        image_width=640,
        image_height=480,
        camera_matrix=(
            (500.0, 0.0, 319.5),
            (0.0, 500.0, 239.5),
            (0.0, 0.0, 1.0),
        ),
        distortion_coefficients=(0.0, 0.0, 0.0, 0.0, 0.0),
    )


def test_matching_image_size_preserves_parameters(calibration):
    original_matrix = calibration.camera_matrix

    calibration.require_image_size(width=640, height=480)

    assert calibration.camera_matrix is original_matrix
    assert calibration.camera_id == "synthetic-camera"


@pytest.mark.parametrize(
    ("width", "height"),
    [(320, 240), (480, 640), (640, 481)],
)
def test_different_image_size_is_rejected(calibration, width, height):
    with pytest.raises(ValueError, match="does not match"):
        calibration.require_image_size(width=width, height=height)


@pytest.mark.parametrize("field", ["image_width", "image_height"])
@pytest.mark.parametrize("bad", [True, 0, -1, 640.0, "640", None])
def test_invalid_declared_dimensions_are_rejected(calibration, field, bad):
    with pytest.raises((TypeError, ValueError)):
        replace(calibration, **{field: bad})


@pytest.mark.parametrize(
    ("width", "height"),
    [(True, 480), (640, False), (640.0, 480), (640, 0)],
)
def test_invalid_runtime_dimensions_are_rejected(calibration, width, height):
    with pytest.raises((TypeError, ValueError)):
        calibration.require_image_size(width=width, height=height)


@pytest.mark.parametrize("field", ["camera_id", "calibration_id"])
@pytest.mark.parametrize("bad", ["", "  ", None, 1])
def test_invalid_identifiers_are_rejected(calibration, field, bad):
    with pytest.raises((TypeError, ValueError)):
        replace(calibration, **{field: bad})


@pytest.mark.parametrize(
    "matrix",
    [
        None,
        [],
        (),
        ((1, 0, 0), (0, 1, 0)),
        ([500, 0, 0], [0, 500, 0], [0, 0, 1]),
    ],
)
def test_invalid_matrix_shape_is_rejected(calibration, matrix):
    with pytest.raises(TypeError):
        replace(calibration, camera_matrix=matrix)


@pytest.mark.parametrize(
    "bad",
    [True, "500", None, float("nan"), float("inf"), 10**1000],
)
def test_invalid_matrix_numbers_are_rejected(calibration, bad):
    matrix = (
        (bad, 0.0, 319.5),
        (0.0, 500.0, 239.5),
        (0.0, 0.0, 1.0),
    )

    with pytest.raises(ValueError, match="finite"):
        replace(calibration, camera_matrix=matrix)


@pytest.mark.parametrize(
    ("row", "column", "bad"),
    [
        (0, 0, 0),
        (1, 1, -1),
        (0, 1, 1),
        (1, 0, 1),
        (2, 0, 1),
        (2, 1, 1),
        (2, 2, 2),
    ],
)
def test_invalid_pinhole_layout_is_rejected(
    calibration, row, column, bad
):
    matrix = [list(values) for values in calibration.camera_matrix]
    matrix[row][column] = bad

    with pytest.raises(ValueError):
        replace(
            calibration,
            camera_matrix=tuple(tuple(values) for values in matrix),
        )


@pytest.mark.parametrize("count", [4, 5, 8, 12, 14])
def test_supported_distortion_lengths(calibration, count):
    value = replace(
        calibration,
        distortion_coefficients=(0.0,) * count,
    )

    assert len(value.distortion_coefficients) == count


@pytest.mark.parametrize("count", [0, 1, 3, 6, 9, 15])
def test_unsupported_distortion_lengths_are_rejected(calibration, count):
    with pytest.raises(ValueError, match="count"):
        replace(calibration, distortion_coefficients=(0.0,) * count)


@pytest.mark.parametrize(
    "bad",
    [True, "0", None, float("nan"), float("inf"), 10**1000],
)
def test_invalid_distortion_values_are_rejected(calibration, bad):
    with pytest.raises(ValueError, match="finite"):
        replace(
            calibration,
            distortion_coefficients=(bad, 0.0, 0.0, 0.0),
        )


def test_mutable_distortion_list_is_rejected(calibration):
    with pytest.raises(TypeError):
        replace(calibration, distortion_coefficients=[0.0] * 5)


def test_calibration_fields_are_immutable(calibration):
    with pytest.raises(FrozenInstanceError):
        calibration.image_width = 320

@pytest.fixture
def calibration_data(calibration):
    return {
        "schema_version": 1,
        "camera_model": "opencv-pinhole",
        "camera_id": calibration.camera_id,
        "calibration_id": calibration.calibration_id,
        "image_width": calibration.image_width,
        "image_height": calibration.image_height,
        "camera_matrix": [
            list(row) for row in calibration.camera_matrix
        ],
        "distortion_coefficients": list(
            calibration.distortion_coefficients
        ),
    }


def test_loads_json_without_changing_parameters(
    tmp_path, calibration, calibration_data
):
    path = tmp_path / "calibration.json"
    path.write_text(json.dumps(calibration_data), encoding="utf-8")

    loaded = load_camera_calibration(path)

    assert loaded == calibration
    assert isinstance(loaded.camera_matrix, tuple)
    assert isinstance(loaded.distortion_coefficients, tuple)


@pytest.mark.parametrize(
    "field",
    [
        "schema_version",
        "camera_model",
        "camera_id",
        "calibration_id",
        "image_width",
        "image_height",
        "camera_matrix",
        "distortion_coefficients",
    ],
)
def test_missing_json_field_is_rejected(
    tmp_path, calibration_data, field
):
    del calibration_data[field]
    path = tmp_path / "calibration.json"
    path.write_text(json.dumps(calibration_data), encoding="utf-8")

    with pytest.raises(ValueError, match="Missing calibration fields"):
        load_camera_calibration(path)


def test_unknown_json_field_is_rejected(tmp_path, calibration_data):
    calibration_data["unexpected"] = 1
    path = tmp_path / "calibration.json"
    path.write_text(json.dumps(calibration_data), encoding="utf-8")

    with pytest.raises(ValueError, match="Unknown calibration fields"):
        load_camera_calibration(path)


@pytest.mark.parametrize("version", [True, 1.0, "1", 2])
def test_unsupported_schema_is_rejected(
    tmp_path, calibration_data, version
):
    calibration_data["schema_version"] = version
    path = tmp_path / "calibration.json"
    path.write_text(json.dumps(calibration_data), encoding="utf-8")

    with pytest.raises(ValueError, match="schema version"):
        load_camera_calibration(path)


def test_fisheye_model_is_not_treated_as_pinhole(
    tmp_path, calibration_data
):
    calibration_data["camera_model"] = "opencv-fisheye"
    path = tmp_path / "calibration.json"
    path.write_text(json.dumps(calibration_data), encoding="utf-8")

    with pytest.raises(ValueError, match="camera model"):
        load_camera_calibration(path)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "{",
        "[]",
        "null",
        '{"camera_id": "first", "camera_id": "second"}',
        '{"camera_matrix": NaN}',
        '{"camera_matrix": Infinity}',
    ],
)
def test_malformed_or_ambiguous_json_is_rejected(tmp_path, text):
    path = tmp_path / "calibration.json"
    path.write_text(text, encoding="utf-8")

    with pytest.raises(ValueError):
        load_camera_calibration(path)


def test_numeric_strings_are_not_coerced(tmp_path, calibration_data):
    calibration_data["camera_matrix"][0][0] = "500"
    path = tmp_path / "calibration.json"
    path.write_text(json.dumps(calibration_data), encoding="utf-8")

    with pytest.raises(ValueError, match="finite"):
        load_camera_calibration(path)


def test_invalid_utf8_is_rejected(tmp_path):
    path = tmp_path / "calibration.json"
    path.write_bytes(b"\xff\xfe")

    with pytest.raises(ValueError, match="UTF-8"):
        load_camera_calibration(path)


def test_oversized_file_is_rejected(tmp_path):
    path = tmp_path / "calibration.json"
    path.write_bytes(b" " * (MAX_CALIBRATION_BYTES + 1))

    with pytest.raises(ValueError, match="64 KiB"):
        load_camera_calibration(path)


def test_missing_file_preserves_file_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_camera_calibration(tmp_path / "missing.json")