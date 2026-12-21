from perception.camera_frame_status import ExampleFrame
from perception.latest_frame import LatestFrame


def test_latest_frame_becomes_stale_until_replaced():
    latest = LatestFrame()
    assert latest.status(now=10.0, max_age_s=2.0) == "missing"

    latest.update(ExampleFrame(image_data=b"first", received_at=10.0))
    assert latest.status(now=11.0, max_age_s=2.0) == "available"
    assert latest.status(now=13.0, max_age_s=2.0) == "stale"

    latest.update(ExampleFrame(image_data=b"second", received_at=13.0))
    assert latest.status(now=13.0, max_age_s=2.0) == "available"

def test_older_frame_does_not_replace_newer_frame():
    latest = LatestFrame()
    latest.update(ExampleFrame(image_data=b"newer", received_at=13.0))
    latest.update(ExampleFrame(image_data=b"older", received_at=10.0))

    assert latest.status(now=14.0, max_age_s=2.0) == "available"