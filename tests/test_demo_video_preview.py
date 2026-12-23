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

def test_aruco_target_is_drawn_on_copy(preview, monkeypatch):
    from perception.aruco_target import ArucoTarget

    pixels = np.full((100, 200, 3), 123, dtype=np.uint8)
    original = pixels.copy()
    preview["frames"] = [
        DecodedVideoFrame(pixels=pixels, received_at=12.0)
    ]
    target = ArucoTarget(
        marker_id=7,
        corners_px=((20, 20), (60, 20), (60, 60), (20, 60)),
    )
    detector = Mock(return_value=target)
    monkeypatch.setattr(demo, "find_aruco_target", detector)
    outline = Mock()
    center = Mock()
    monkeypatch.setattr(demo.cv2, "polylines", outline)
    monkeypatch.setattr(demo.cv2, "drawMarker", center)

    demo.main(["example.avi", "--aruco-id", "7"])

    detector.assert_called_once()
    assert detector.call_args.args[0] is pixels
    assert detector.call_args.kwargs == {"expected_id": 7}

    shown = demo.cv2.imshow.call_args.args[1]
    assert outline.call_args.args[0] is shown
    assert center.call_args.args[0] is shown
    assert center.call_args.args[1] == (40, 40)
    assert not np.shares_memory(shown, pixels)
    np.testing.assert_array_equal(pixels, original)

    labels = [call.args[1] for call in demo.cv2.putText.call_args_list]
    assert "ArUco ID 7: found" in labels
    assert preview["closed"]


def test_missing_aruco_target_has_no_annotation(preview, monkeypatch):
    preview["frames"] = [
        DecodedVideoFrame(
            pixels=np.zeros((100, 200, 3), dtype=np.uint8),
            received_at=12.0,
        )
    ]
    monkeypatch.setattr(demo, "find_aruco_target", Mock(return_value=None))
    outline = Mock()
    center = Mock()
    monkeypatch.setattr(demo.cv2, "polylines", outline)
    monkeypatch.setattr(demo.cv2, "drawMarker", center)

    demo.main(["example.avi", "--aruco-id", "7"])

    outline.assert_not_called()
    center.assert_not_called()
    labels = [call.args[1] for call in demo.cv2.putText.call_args_list]
    assert labels[-1] == "ArUco ID 7: not found"


def test_stale_frame_is_not_sent_to_aruco_detector(preview, monkeypatch):
    preview["frames"] = [
        DecodedVideoFrame(
            pixels=np.full((100, 200, 3), 123, dtype=np.uint8),
            received_at=10.0,
        )
    ]
    detector = Mock()
    monkeypatch.setattr(demo, "find_aruco_target", detector)

    demo.main(["example.avi", "--aruco-id", "7"])

    detector.assert_not_called()
    shown = demo.cv2.imshow.call_args.args[1]
    assert np.all(shown == 0)


def test_frame_expiring_during_aruco_detection_is_hidden(
    preview, monkeypatch
):
    from perception.aruco_target import ArucoTarget

    clock = [13.0]
    monkeypatch.setattr(demo.time, "monotonic", lambda: clock[0])
    preview["frames"] = [
        DecodedVideoFrame(
            pixels=np.full((100, 200, 3), 123, dtype=np.uint8),
            received_at=12.0,
        )
    ]

    def slow_detection(pixels, *, expected_id):
        clock[0] = 16.0
        return ArucoTarget(
            marker_id=expected_id,
            corners_px=((20, 20), (60, 20), (60, 60), (20, 60)),
        )

    monkeypatch.setattr(demo, "find_aruco_target", slow_detection)
    outline = Mock()
    center = Mock()
    monkeypatch.setattr(demo.cv2, "polylines", outline)
    monkeypatch.setattr(demo.cv2, "drawMarker", center)

    demo.main(["example.avi", "--aruco-id", "7"])

    outline.assert_not_called()
    center.assert_not_called()
    shown = demo.cv2.imshow.call_args.args[1]
    assert np.all(shown == 0)
    labels = [call.args[1] for call in demo.cv2.putText.call_args_list]
    assert labels[-1] == "ArUco ID 7: skipped: stale frame"


@pytest.mark.parametrize(
    "options",
    [
        ["--aruco-id=-1"],
        ["--aruco-id=50"],
        ["--detect-green", "--aruco-id", "7"],
    ],
)
def test_invalid_detection_options_fail_before_opening_source(
    preview, options
):
    with pytest.raises(SystemExit) as error:
        demo.main(["example.avi", *options])

    assert error.value.code == 2
    assert not preview["closed"]
    demo.cv2.namedWindow.assert_not_called()


def test_duplicate_aruco_targets_fail_and_close_source(preview, monkeypatch):
    preview["frames"] = [
        DecodedVideoFrame(
            pixels=np.zeros((100, 200, 3), dtype=np.uint8),
            received_at=12.0,
        )
    ]
    monkeypatch.setattr(
        demo,
        "find_aruco_target",
        Mock(side_effect=ValueError("Multiple markers have the expected ID.")),
    )

    with pytest.raises(SystemExit) as error:
        demo.main(["example.avi", "--aruco-id", "7"])

    assert error.value.code == 1
    assert preview["closed"]
    demo.cv2.imshow.assert_not_called()

def test_video_detection_preserves_provenance_in_perception_result(
    preview, monkeypatch
):
    from perception.contracts import perception_availability
    from sensors.contracts import SensorStatus

    dictionary = demo.cv2.aruco.getPredefinedDictionary(
        demo.cv2.aruco.DICT_4X4_50
    )
    marker = demo.cv2.aruco.generateImageMarker(dictionary, 7, 120)
    gray = np.full((240, 320), 255, dtype=np.uint8)
    gray[60:180, 100:220] = marker
    pixels = demo.cv2.cvtColor(gray, demo.cv2.COLOR_GRAY2BGR)
    original = pixels.copy()

    preview["frames"] = [
        DecodedVideoFrame(pixels=pixels, received_at=12.0)
    ]

    captured = []
    original_adapter = demo.aruco_result

    def capture_result(target, **options):
        result = original_adapter(target, **options)
        captured.append(result)
        return result

    monkeypatch.setattr(demo, "aruco_result", capture_result)

    demo.main(["example.avi", "--aruco-id", "7"])

    assert len(captured) == 1
    result = captured[0]
    assert result.status is SensorStatus.AVAILABLE
    assert result.result_id == "frame-1"
    assert result.processing.processor_id == "aruco-4x4-50"
    assert result.processing.started_at == 13.0
    assert result.processing.completed_at == 13.0

    source = result.provenance[0]
    assert source.received_at == 12.0
    assert source.message_id == "frame-1"
    assert source.measured_at is None
    dimensions = {item.name: item.value for item in source.measurements}
    assert dimensions == {"image_width": 320, "image_height": 240}

    measurements = {item.name: item.value for item in result.measurements}
    assert measurements["marker_id"] == 7
    assert measurements["center_x"] == pytest.approx(159.5, abs=1.0)
    assert measurements["center_y"] == pytest.approx(119.5, abs=1.0)

    assert perception_availability(
        result,
        now=13.0,
        max_receipt_age=2.0,
        max_result_age=2.0,
    ).available
    assert not perception_availability(
        result,
        now=14.1,
        max_receipt_age=2.0,
        max_result_age=2.0,
    ).available

    np.testing.assert_array_equal(pixels, original)
    assert preview["closed"]

def test_preview_uses_passive_landing_assessment(preview, monkeypatch):
    from perception.aruco_target import ArucoTarget

    preview["frames"] = [
        DecodedVideoFrame(
            pixels=np.zeros((100, 200, 3), dtype=np.uint8),
            received_at=12.0,
        )
    ]
    monkeypatch.setattr(
        demo,
        "find_aruco_target",
        Mock(return_value=ArucoTarget(
            marker_id=7,
            corners_px=((20, 20), (60, 20), (60, 60), (20, 60)),
        )),
    )

    captured = []
    original_assess = demo.target_data_availability

    def assess(value, **options):
        assessment = original_assess(value, **options)
        captured.append((value, options, assessment))
        return assessment

    monkeypatch.setattr(demo, "target_data_availability", assess)

    demo.main(["example.avi", "--aruco-id", "7"])

    assert len(captured) == 1
    value, options, assessment = captured[0]
    assert assessment.available
    assert assessment.report is value.report
    assert value.report.target_id == "aruco:DICT_4X4_50:7"
    assert value.report.result.provenance[0].received_at == 12.0
    assert options["expected_processor_id"] == "aruco-4x4-50"
    assert options["now_clock"] == value.contract.receipt_clock
    assert options["now_clock"].epoch_id
    assert value.contract.frame.axes == ("x", "y")

    units = {
        item.name: item.unit for item in value.contract.measurements
    }
    assert units["center_x"] == "px"
    assert units["center_y"] == "px"
    assert preview["closed"]


def test_rejected_landing_target_is_not_drawn(preview, monkeypatch):
    from landing_interfaces.contracts import InterfaceAvailability
    from perception.aruco_target import ArucoTarget

    preview["frames"] = [
        DecodedVideoFrame(
            pixels=np.zeros((100, 200, 3), dtype=np.uint8),
            received_at=12.0,
        )
    ]
    monkeypatch.setattr(
        demo,
        "find_aruco_target",
        Mock(return_value=ArucoTarget(
            marker_id=7,
            corners_px=((20, 20), (60, 20), (60, 60), (20, 60)),
        )),
    )
    assessor = Mock(
        return_value=InterfaceAvailability(reason="UNIT_MISMATCH")
    )
    monkeypatch.setattr(demo, "target_data_availability", assessor)
    outline = Mock()
    center = Mock()
    monkeypatch.setattr(demo.cv2, "polylines", outline)
    monkeypatch.setattr(demo.cv2, "drawMarker", center)

    demo.main(["example.avi", "--aruco-id", "7"])

    assessor.assert_called_once()
    outline.assert_not_called()
    center.assert_not_called()
    labels = [call.args[1] for call in demo.cv2.putText.call_args_list]
    assert labels[-1] == "ArUco ID 7: rejected: UNIT_MISMATCH"
    assert preview["closed"]

def test_accepted_target_displays_image_center_offset(preview, monkeypatch):
    from perception.aruco_target import ArucoTarget

    preview["frames"] = [
        DecodedVideoFrame(
            pixels=np.zeros((100, 200, 3), dtype=np.uint8),
            received_at=12.0,
        )
    ]
    monkeypatch.setattr(
        demo,
        "find_aruco_target",
        Mock(return_value=ArucoTarget(
            marker_id=7,
            corners_px=((20, 20), (60, 20), (60, 60), (20, 60)),
        )),
    )

    demo.main(["example.avi", "--aruco-id", "7"])

    labels = [call.args[1] for call in demo.cv2.putText.call_args_list]
    assert "Offset: dx=-59.5, dy=-9.5 px" in labels
    assert preview["closed"]