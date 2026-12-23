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

    demo.main(["example.avi", "--max-frames", "2"])

    assert delivered == [10.0, 11.0]
    assert closed == [True]
    assert capsys.readouterr().out.splitlines() == [
        "Frame 1 | Size: 64 x 48 | Local received at: 10.000000 s",
        "Frame 2 | Size: 64 x 48 | Local received at: 11.000000 s",
    ]