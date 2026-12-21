import pytest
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

@pytest.mark.parametrize("received_at", [float("nan"), float("inf")])
def test_invalid_receipt_time_does_not_replace_stored_frame(received_at):
    latest = LatestFrame()
    latest.update(ExampleFrame(image_data=b"valid", received_at=13.0))

    with pytest.raises(ValueError, match="Receipt time must be finite"):
        latest.update(ExampleFrame(image_data=b"invalid", received_at=received_at))

    assert latest.status(now=14.0, max_age_s=2.0) == "available"

def test_get_fresh_frame_returns_only_a_current_frame():
    latest = LatestFrame()
    assert latest.get_fresh_frame(now=10.0, max_age_s=2.0) is None

    frame = ExampleFrame(image_data=b"example", received_at=10.0)
    latest.update(frame)

    assert latest.get_fresh_frame(now=12.0, max_age_s=2.0) is frame
    assert latest.get_fresh_frame(now=13.0, max_age_s=2.0) is None