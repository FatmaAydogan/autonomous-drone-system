from contextlib import contextmanager
from unittest.mock import Mock

import pytest

pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from perception.offline_video_source import DecodedVideoFrame
from simulation import demo_video_preview as demo


@pytest.fixture
def preview(monkeypatch):
    state = {"frames": [], "closed": False}

    @contextmanager
    def open_example_video(path):
        try:
            yield iter(state["frames"])
        finally:
            state["closed"] = True

    monkeypatch.setattr(
        demo, "open_timestamped_video_frames", open_example_video
    )
    monkeypatch.setattr(demo.time, "monotonic", lambda: 13.0)

    # Replace GUI operations so tests never open a window.
    for name in (
        "namedWindow",
        "imshow",
        "putText",
        "destroyAllWindows",
    ):
        monkeypatch.setattr(demo.cv2, name, Mock())

    monkeypatch.setattr(demo.cv2, "waitKey", Mock(return_value=ord("q")))
    monkeypatch.setattr(
        demo.cv2, "getWindowProperty", Mock(return_value=1)
    )
    return state


@pytest.mark.parametrize(
    ("received_at", "fresh"),
    [(12.0, True), (10.0, False)],
)
def test_preview_preserves_source_and_hides_stale_pixels(preview, fresh, received_at):
    original = np.full((100, 200, 3), 123, dtype=np.uint8)
    preview["frames"] = [
        DecodedVideoFrame(pixels=original, received_at=received_at)
    ]

    demo.main(["example.avi"])

    shown = demo.cv2.imshow.call_args.args[1]
    assert not np.shares_memory(shown, original)
    assert np.all(original == 123)
    assert np.all(shown == (123 if fresh else 0))

    labels = [
        call.args[1] for call in demo.cv2.putText.call_args_list
    ]
    expected = "available" if fresh else "stale | image hidden"
    assert labels[0] == f"Frame 1 | Receipt status: {expected}"

    assert preview["closed"]
    demo.cv2.destroyAllWindows.assert_called_once()


def test_quit_does_not_read_another_frame(preview):
    delivered = []

    def frames():
        for index in range(3):
            delivered.append(index)
            yield DecodedVideoFrame(
                pixels=np.zeros((100, 200, 3), dtype=np.uint8),
                received_at=12.0,
            )

    preview["frames"] = frames()

    demo.main(["example.avi"])

    assert delivered == [0]
    assert preview["closed"]
    demo.cv2.destroyAllWindows.assert_called_once()


def test_display_error_closes_source_and_window(preview, capsys):
    preview["frames"] = [
        DecodedVideoFrame(
            pixels=np.zeros((100, 200, 3), dtype=np.uint8),
            received_at=12.0,
        )
    ]
    demo.cv2.imshow.side_effect = demo.cv2.error("synthetic display failure")

    with pytest.raises(SystemExit) as error:
        demo.main(["example.avi"])

    assert error.value.code == 1
    assert "Video preview failed:" in capsys.readouterr().err
    assert preview["closed"]
    demo.cv2.destroyAllWindows.assert_called_once()


def test_empty_video_fails_without_opening_window(preview, capsys):
    with pytest.raises(SystemExit) as error:
        demo.main(["example.avi"])

    assert error.value.code == 1
    assert "no frames were decoded" in capsys.readouterr().err
    assert preview["closed"]
    demo.cv2.namedWindow.assert_not_called()
    demo.cv2.destroyAllWindows.assert_not_called()

def test_green_detection_receives_fresh_source_pixels(
    preview, monkeypatch
):
    pixels = np.full((100, 200, 3), 123, dtype=np.uint8)
    original = pixels.copy()
    preview["frames"] = [
        DecodedVideoFrame(pixels=pixels, received_at=12.0)
    ]
    detector = Mock(return_value=(20, 40, 30, 20))
    monkeypatch.setattr(demo, "find_green_region", detector)
    rectangle = Mock()
    monkeypatch.setattr(demo.cv2, "rectangle", rectangle)

    demo.main(["example.avi", "--detect-green"])

    detector.assert_called_once()
    assert detector.call_args.args[0] is pixels
    shown = demo.cv2.imshow.call_args.args[1]
    assert rectangle.call_args.args[0] is shown
    assert rectangle.call_args.args[1:3] == ((20, 40), (49, 59))
    np.testing.assert_array_equal(pixels, original)


def test_stale_frame_is_not_sent_to_detector(preview, monkeypatch):
    preview["frames"] = [
        DecodedVideoFrame(
            pixels=np.full((100, 200, 3), 123, dtype=np.uint8),
            received_at=10.0,
        )
    ]
    detector = Mock()
    monkeypatch.setattr(demo, "find_green_region", detector)

    demo.main(["example.avi", "--detect-green"])

    detector.assert_not_called()
    shown = demo.cv2.imshow.call_args.args[1]
    assert np.all(shown == 0)


def test_frame_expiring_during_detection_is_hidden(preview, monkeypatch):
    clock = [13.0]
    monkeypatch.setattr(demo.time, "monotonic", lambda: clock[0])
    preview["frames"] = [
        DecodedVideoFrame(
            pixels=np.full((100, 200, 3), 123, dtype=np.uint8),
            received_at=12.0,
        )
    ]

    def slow_detection(pixels):
        clock[0] = 16.0
        return (20, 40, 30, 20)

    monkeypatch.setattr(demo, "find_green_region", slow_detection)
    rectangle = Mock()
    monkeypatch.setattr(demo.cv2, "rectangle", rectangle)

    demo.main(["example.avi", "--detect-green"])

    rectangle.assert_not_called()
    shown = demo.cv2.imshow.call_args.args[1]
    assert np.all(shown == 0)
    labels = [
        call.args[1] for call in demo.cv2.putText.call_args_list
    ]
    assert labels[-1] == "Green region: skipped: stale frame"

def test_missing_green_region_is_reported_without_drawing(
    preview, monkeypatch
):
    preview["frames"] = [
        DecodedVideoFrame(
            pixels=np.zeros((100, 200, 3), dtype=np.uint8),
            received_at=12.0,
        )
    ]
    detector = Mock(return_value=None)
    monkeypatch.setattr(demo, "find_green_region", detector)
    rectangle = Mock()
    monkeypatch.setattr(demo.cv2, "rectangle", rectangle)

    demo.main(["example.avi", "--detect-green"])

    detector.assert_called_once()
    rectangle.assert_not_called()
    labels = [
        call.args[1] for call in demo.cv2.putText.call_args_list
    ]
    assert labels[-1] == "Green region: not found"
    assert preview["closed"]