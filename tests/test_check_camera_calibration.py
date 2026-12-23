import json
from unittest.mock import Mock

import pytest

pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from simulation import check_camera_calibration as demo


@pytest.fixture
def calibration_path(tmp_path):
    # Synthetic parameters only.
    path = tmp_path / "calibration.json"
    path.write_text(
        json.dumps({
            "schema_version": 1,
            "camera_model": "opencv-pinhole",
            "camera_id": "test-camera",
            "calibration_id": "test-calibration",
            "image_width": 640,
            "image_height": 480,
            "camera_matrix": [
                [500.0, 0.0, 319.5],
                [0.0, 500.0, 239.5],
                [0.0, 0.0, 1.0],
            ],
            "distortion_coefficients": [0.0] * 5,
        }),
        encoding="utf-8",
    )
    return path


def test_matching_frame_reports_limited_success(
    calibration_path, monkeypatch, capsys
):
    reader = Mock(
        return_value=np.zeros((480, 640, 3), dtype=np.uint8)
    )
    monkeypatch.setattr(demo, "read_first_video_frame", reader)

    demo.main([
        str(calibration_path), "video.avi",
        "--camera-id", "test-camera",
    ])

    lines = capsys.readouterr().out.splitlines()
    assert "First frame size: 640 x 480" in lines
    assert lines[-1] == (
        "Calibration accuracy and video camera origin remain unverified."
    )
    reader.assert_called_once()


def test_wrong_camera_is_rejected_before_reading_video(
    calibration_path, monkeypatch, capsys
):
    reader = Mock()
    monkeypatch.setattr(demo, "read_first_video_frame", reader)

    with pytest.raises(SystemExit) as error:
        demo.main([
            str(calibration_path), "video.avi",
            "--camera-id", "other-camera",
        ])

    assert error.value.code == 1
    reader.assert_not_called()
    output = capsys.readouterr()
    assert output.out == ""
    assert "camera identity does not match" in output.err


def test_wrong_frame_size_is_rejected(
    calibration_path, monkeypatch, capsys
):
    monkeypatch.setattr(
        demo,
        "read_first_video_frame",
        Mock(return_value=np.zeros((240, 320, 3), dtype=np.uint8)),
    )

    with pytest.raises(SystemExit) as error:
        demo.main([
            str(calibration_path), "video.avi",
            "--camera-id", "test-camera",
        ])

    assert error.value.code == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert "Image size does not match" in output.err


def test_video_read_failure_is_reported(
    calibration_path, monkeypatch, capsys
):
    monkeypatch.setattr(
        demo,
        "read_first_video_frame",
        Mock(side_effect=ValueError("Could not read the first video frame.")),
    )

    with pytest.raises(SystemExit) as error:
        demo.main([
            str(calibration_path), "video.avi",
            "--camera-id", "test-camera",
        ])

    assert error.value.code == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert "Could not read the first video frame" in output.err


def test_missing_calibration_does_not_open_video(
    tmp_path, monkeypatch, capsys
):
    reader = Mock()
    monkeypatch.setattr(demo, "read_first_video_frame", reader)

    with pytest.raises(SystemExit) as error:
        demo.main([
            str(tmp_path / "missing.json"), "video.avi",
            "--camera-id", "test-camera",
        ])

    assert error.value.code == 1
    reader.assert_not_called()
    assert "Calibration check failed:" in capsys.readouterr().err