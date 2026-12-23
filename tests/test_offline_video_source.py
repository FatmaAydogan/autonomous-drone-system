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

def test_video_frames_are_returned_in_order(tmp_path, monkeypatch):
    path = tmp_path / "example.avi"
    path.touch()
    first = np.zeros((2, 3, 3), dtype=np.uint8)
    second = np.ones((2, 3, 3), dtype=np.uint8)

    capture = MagicMock()
    capture.isOpened.return_value = True
    capture.read.side_effect = [(True, first), (True, second), (False, None)]
    monkeypatch.setattr(
        offline_video_source.cv2, "VideoCapture", lambda filename: capture
    )

    with offline_video_source.open_video_frames(path) as frames:
        received = list(frames)

    assert len(received) == 2
    assert received[0] is first
    assert received[1] is second
    capture.release.assert_called_once()


def test_video_source_is_released_when_iteration_stops_early(tmp_path, monkeypatch):
    path = tmp_path / "example.avi"
    path.touch()
    frame = np.zeros((2, 3, 3), dtype=np.uint8)

    capture = MagicMock()
    capture.isOpened.return_value = True
    capture.read.return_value = (True, frame)
    monkeypatch.setattr(
        offline_video_source.cv2, "VideoCapture", lambda filename: capture
    )

    with offline_video_source.open_video_frames(path) as frames:
        assert next(frames) is frame

    capture.read.assert_called_once()
    capture.release.assert_called_once()

def test_reads_all_frames_from_real_video_in_order(tmp_path):
    path = tmp_path / "sequence.avi"
    writer = cv2.VideoWriter(
        str(path),
        cv2.VideoWriter_fourcc(*"MJPG"),
        5.0,
        (64, 48),
    )

    try:
        if not writer.isOpened():
            pytest.skip("MJPG video writer is unavailable in this environment.")

        for color in ((0, 0, 255), (0, 255, 0), (255, 0, 0)):
            writer.write(np.full((48, 64, 3), color, dtype=np.uint8))
    finally:
        writer.release()

    with offline_video_source.open_video_frames(path) as frames:
        dominant_channels = []
        for frame in frames:
            assert frame.shape == (48, 64, 3)
            mean_color = frame.mean(axis=(0, 1))
            dominant_channels.append(int(mean_color.argmax()))

    assert dominant_channels == [2, 1, 0]

def test_timestamped_frame_keeps_its_delivery_time(tmp_path, monkeypatch):
    path = tmp_path / "example.avi"
    path.touch()
    pixels = np.zeros((2, 3, 3), dtype=np.uint8)

    capture = MagicMock()
    capture.isOpened.return_value = True
    capture.read.return_value = (True, pixels)
    clock = {"now": 10.0}

    monkeypatch.setattr(
        offline_video_source.cv2, "VideoCapture", lambda filename: capture
    )
    monkeypatch.setattr(
        offline_video_source.time, "monotonic", lambda: clock["now"]
    )

    with offline_video_source.open_timestamped_video_frames(path) as frames:
        frame = next(frames)
        clock["now"] = 13.0

        assert frame.pixels is pixels
        assert frame.received_at == 10.0

    capture.release.assert_called_once()

def test_each_video_frame_gets_its_own_delivery_time(tmp_path, monkeypatch):
    path = tmp_path / "example.avi"
    path.touch()
    first_pixels = np.zeros((2, 3, 3), dtype=np.uint8)
    second_pixels = np.ones((2, 3, 3), dtype=np.uint8)

    capture = MagicMock()
    capture.isOpened.return_value = True
    capture.read.side_effect = [
        (True, first_pixels),
        (True, second_pixels),
        (False, None),
    ]
    clock = {"now": 10.0}

    monkeypatch.setattr(
        offline_video_source.cv2, "VideoCapture", lambda filename: capture
    )
    monkeypatch.setattr(
        offline_video_source.time, "monotonic", lambda: clock["now"]
    )

    with offline_video_source.open_timestamped_video_frames(path) as frames:
        first = next(frames)
        clock["now"] = 11.0
        second = next(frames)

        assert first.received_at == 10.0
        assert second.received_at == 11.0
        assert first.pixels is first_pixels
        assert second.pixels is second_pixels
        assert list(frames) == []

    capture.release.assert_called_once()

@pytest.mark.parametrize(
    ("now", "expected"),
    [(11.0, "available"), (12.0, "available"), (13.0, "stale")],
)
def test_video_frame_status_uses_original_receipt_time(now, expected):
    pixels = np.zeros((2, 3, 3), dtype=np.uint8)
    frame = offline_video_source.DecodedVideoFrame(
        pixels=pixels, received_at=10.0
    )

    assert frame.status(now=now, max_age_s=2.0) == expected
    assert frame.received_at == 10.0

def test_video_frame_returns_pixels_only_while_fresh():
    pixels = np.zeros((2, 3, 3), dtype=np.uint8)
    frame = offline_video_source.DecodedVideoFrame(
        pixels=pixels, received_at=10.0
    )

    assert frame.get_fresh_pixels(now=12.0, max_age_s=2.0) is pixels
    assert frame.get_fresh_pixels(now=13.0, max_age_s=2.0) is None