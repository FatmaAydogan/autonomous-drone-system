from contextlib import contextmanager

import pytest

pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from perception.offline_video_source import DecodedVideoFrame
from simulation import demo_timestamped_video as demo


def test_demo_stops_at_frame_limit_and_closes_source(monkeypatch, capsys):
    pixels = np.zeros((48, 64, 3), dtype=np.uint8)
    delivered = []
    closed = []

    @contextmanager
    def open_example_video(path):
        def frames():
            for received_at in (10.0, 11.0, 12.0):
                delivered.append(received_at)
                yield DecodedVideoFrame(
                    pixels=pixels, received_at=received_at
                )

        try:
            yield frames()
        finally:
            closed.append(True)

    monkeypatch.setattr(demo, "open_timestamped_video_frames", open_example_video)

    monkeypatch.setattr(demo.time, "monotonic", lambda: 11.0)
    demo.main(["example.avi", "--max-frames", "2"])

    assert delivered == [10.0, 11.0]
    assert closed == [True]
    assert capsys.readouterr().out.splitlines() == [
        "Frame 1 | Size: 64 x 48 | Local received at: 10.000000 s | Status: available",
        "Frame 2 | Size: 64 x 48 | Local received at: 11.000000 s | Status: available",
    ]

def test_demo_reports_no_decoded_frames_and_closes_source(monkeypatch, capsys):
    closed = []

    @contextmanager
    def open_empty_video(path):
        try:
            yield iter(())
        finally:
            closed.append(True)

    monkeypatch.setattr(demo, "open_timestamped_video_frames", open_empty_video)

    with pytest.raises(SystemExit) as error:
        demo.main(["example.avi"])

    output = capsys.readouterr()
    assert error.value.code == 1
    assert output.out == ""
    assert "no frames were decoded" in output.err
    assert closed == [True]


def test_demo_reports_read_error_and_closes_source(monkeypatch, capsys):
    closed = []
    pixels = np.zeros((48, 64, 3), dtype=np.uint8)

    @contextmanager
    def open_failing_video(path):
        def frames():
            yield DecodedVideoFrame(pixels=pixels, received_at=10.0)
            raise ValueError("Simulated video read failure")

        try:
            yield frames()
        finally:
            closed.append(True)

    monkeypatch.setattr(demo, "open_timestamped_video_frames", open_failing_video)
    monkeypatch.setattr(demo.time, "monotonic", lambda: 11.0)

    with pytest.raises(SystemExit) as error:
        demo.main(["example.avi"])

    output = capsys.readouterr()
    assert error.value.code == 1
    assert len(output.out.splitlines()) == 1
    assert "Video demo failed: Simulated video read failure" in output.err
    assert closed == [True]

def test_demo_skips_pixels_from_a_stale_frame(monkeypatch, capsys):
    @contextmanager
    def open_stale_video(path):
        yield iter([
            DecodedVideoFrame(
                pixels=np.zeros((48, 64, 3), dtype=np.uint8),
                received_at=10.0,
            )
        ])

    monkeypatch.setattr(demo, "open_timestamped_video_frames", open_stale_video)
    monkeypatch.setattr(demo.time, "monotonic", lambda: 13.0)

    demo.main(["example.avi"])

    assert capsys.readouterr().out.splitlines() == [
        "Frame 1 | Status: stale | Pixels: skipped"
    ]