"""Validate declared OpenCV pinhole calibration; no accuracy certification."""
import json
from dataclasses import dataclass
from pathlib import Path

from numeric_validation import is_finite_number


def _positive_dimension(value: int, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer.")
    if value <= 0:
        raise ValueError(f"{name} must be positive.")


@dataclass(frozen=True)
class CameraCalibration:
    """Immutable parameters for one camera and calibrated image geometry.

    Numeric validity does not prove calibration accuracy or camera identity.
    Cropping, resizing, zoom and focus changes require separate consideration.
    Only the standard OpenCV pinhole distortion model is supported.
    """

    camera_id: str
    calibration_id: str
    image_width: int
    image_height: int
    camera_matrix: tuple[
        tuple[float, float, float],
        tuple[float, float, float],
        tuple[float, float, float],
    ]
    distortion_coefficients: tuple[float, ...]

    def __post_init__(self) -> None:
        for name in ("camera_id", "calibration_id"):
            value = getattr(self, name)
            if not isinstance(value, str):
                raise TypeError(f"{name} must be text.")
            if not value.strip():
                raise ValueError(f"{name} must not be empty.")

        _positive_dimension(self.image_width, "Image width")
        _positive_dimension(self.image_height, "Image height")

        matrix = self.camera_matrix
        if (
            not isinstance(matrix, tuple)
            or len(matrix) != 3
            or any(
                not isinstance(row, tuple) or len(row) != 3
                for row in matrix
            )
        ):
            raise TypeError("Camera matrix must be a 3x3 tuple of tuples.")

        if any(
            not is_finite_number(value)
            for row in matrix
            for value in row
        ):
            raise ValueError("Camera matrix values must be finite numbers.")

        if matrix[0][0] <= 0 or matrix[1][1] <= 0:
            raise ValueError("Focal lengths must be positive.")

        if (
            matrix[0][1] != 0
            or matrix[1][0] != 0
            or matrix[2] != (0, 0, 1)
        ):
            raise ValueError("Unsupported pinhole camera matrix layout.")

        coefficients = self.distortion_coefficients
        if not isinstance(coefficients, tuple):
            raise TypeError("Distortion coefficients must be a tuple.")
        if len(coefficients) not in (4, 5, 8, 12, 14):
            raise ValueError("Unsupported distortion coefficient count.")
        if any(not is_finite_number(value) for value in coefficients):
            raise ValueError("Distortion coefficients must be finite numbers.")

    def require_image_size(self, *, width: int, height: int) -> None:
        """Reject size mismatches without scaling calibration parameters.

        Matching dimensions alone do not establish matching crop, camera,
        lens configuration or calibration accuracy.
        """
        _positive_dimension(width, "Image width")
        _positive_dimension(height, "Image height")
        if (width, height) != (self.image_width, self.image_height):
            raise ValueError("Image size does not match the calibration.")

MAX_CALIBRATION_BYTES = 64 * 1024

_CALIBRATION_FIELDS = {
    "schema_version",
    "camera_model",
    "camera_id",
    "calibration_id",
    "image_width",
    "image_height",
    "camera_matrix",
    "distortion_coefficients",
}


def _unique_json_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate calibration field: {key}")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"Nonstandard JSON numeric constant: {value}")


def load_camera_calibration(path: Path) -> CameraCalibration:
    """Read a bounded UTF-8 JSON file without coercing parameter values.

    Only schema version 1 and the standard OpenCV pinhole model are accepted.
    File access errors propagate as OSError. Structural and numeric errors
    are rejected before a calibration object is returned.
    """
    with path.open("rb") as stream:
        raw = stream.read(MAX_CALIBRATION_BYTES + 1)

    if len(raw) > MAX_CALIBRATION_BYTES:
        raise ValueError("Calibration file exceeds the 64 KiB limit.")

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError("Calibration file must use UTF-8.") from error

    data = json.loads(
        text,
        object_pairs_hook=_unique_json_object,
        parse_constant=_reject_json_constant,
    )
    if not isinstance(data, dict):
        raise ValueError("Calibration JSON must contain an object.")

    missing = _CALIBRATION_FIELDS - data.keys()
    extra = data.keys() - _CALIBRATION_FIELDS
    if missing:
        raise ValueError(
            f"Missing calibration fields: {', '.join(sorted(missing))}"
        )
    if extra:
        raise ValueError(
            f"Unknown calibration fields: {', '.join(sorted(extra))}"
        )

    version = data["schema_version"]
    if type(version) is not int or version != 1:
        raise ValueError("Only calibration schema version 1 is supported.")
    if data["camera_model"] != "opencv-pinhole":
        raise ValueError("Only the opencv-pinhole camera model is supported.")

    matrix = data["camera_matrix"]
    if (
        not isinstance(matrix, list)
        or len(matrix) != 3
        or any(not isinstance(row, list) or len(row) != 3 for row in matrix)
    ):
        raise ValueError("Camera matrix must contain three rows of three values.")

    coefficients = data["distortion_coefficients"]
    if not isinstance(coefficients, list):
        raise ValueError("Distortion coefficients must be a JSON array.")

    return CameraCalibration(
        camera_id=data["camera_id"],
        calibration_id=data["calibration_id"],
        image_width=data["image_width"],
        image_height=data["image_height"],
        camera_matrix=tuple(tuple(row) for row in matrix),
        distortion_coefficients=tuple(coefficients),
    )
