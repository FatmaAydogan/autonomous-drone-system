from unittest.mock import MagicMock

from perception import offline_video_source
import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from perception.offline_video_source import read_first_video_frame


def test_reads_first_frame_from_local_video(tmp_path):
    path = tmp_path / "example.avi"
    writer = cv2.VideoWriter(
        str(path),
        cv2.VideoWriter_fourcc(*"MJPG"),
        5.0,
        (64, 48),
    )

    try:
        if not writer.isOpened():
            pytest.skip("MJPG video writer is unavailable in this environment.")

        image = np.full((48, 64, 3), (0, 0, 255), dtype=np.uint8)
        writer.write(image)
    finally:
        writer.release()

    frame = read_first_video_frame(path)

    assert frame.shape == (48, 64, 3)
    assert frame.dtype == np.uint8


def test_missing_video_file_is_rejected(tmp_path):
    with pytest.raises(FileNotFoundError, match="Video file not found"):
        read_first_video_frame(tmp_path / "missing.avi")

def test_video_source_is_released_when_reading_fails(tmp_path, monkeypatch):
    path = tmp_path / "example.avi"
    path.touch()

    capture = MagicMock()
    capture.isOpened.return_value = True
    capture.read.return_value = (False, None)
    monkeypatch.setattr(
        offline_video_source.cv2,
        "VideoCapture",
        lambda filename: capture,
    )

    with pytest.raises(ValueError, match="Could not read the first video frame"):
        read_first_video_frame(path)

    capture.release.assert_called_once()