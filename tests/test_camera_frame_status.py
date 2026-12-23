import pytest

from perception.camera_frame_status import ExampleFrame, classify_frame_receipt


@pytest.mark.parametrize(
    ("received_at", "now", "expected"),
    [
        pytest.param(10.0, 11.0, "available", id="recent-frame"),
        pytest.param(10.0, 12.0, "available", id="exact-age-limit"),
        pytest.param(10.0, 12.1, "stale", id="past-age-limit"),
        pytest.param(None, 12.0, "missing", id="no-frame-received"),
    ],
)
def test_classify_frame_receipt(received_at, now, expected):
    assert classify_frame_receipt(
        received_at=received_at,
        now=now,
        max_age_s=2.0,
    ) == expected

def test_rechecking_same_frame_uses_original_receipt_time():
    received_at = 10.0

    assert classify_frame_receipt(
        received_at=received_at, now=11.0, max_age_s=2.0
    ) == "available"

    assert classify_frame_receipt(
        received_at=received_at, now=13.0, max_age_s=2.0
    ) == "stale"

def test_frame_keeps_its_receipt_time_across_checks():
    frame = ExampleFrame(image_data=b"example image", received_at=10.0)

    assert frame.status(now=11.0, max_age_s=2.0) == "available"
    assert frame.status(now=13.0, max_age_s=2.0) == "stale"
    assert frame.received_at == 10.0

def test_future_receipt_time_is_rejected():
    with pytest.raises(ValueError, match="Receipt time cannot be in the future"):
        classify_frame_receipt(received_at=13.0, now=12.0, max_age_s=2.0)

@pytest.mark.parametrize("received_at", [float("nan"), float("inf")])
def test_non_finite_receipt_time_is_rejected(received_at):
    with pytest.raises(ValueError, match="Receipt time must be finite"):
        classify_frame_receipt(received_at=received_at, now=12.0, max_age_s=2.0)

@pytest.mark.parametrize(
    ("now", "max_age_s", "message"),
    [
        (float("nan"), 2.0, "Check time must be finite"),
        (12.0, float("nan"), "Maximum age must be finite and positive"),
        (12.0, float("inf"), "Maximum age must be finite and positive"),
        (12.0, 0.0, "Maximum age must be finite and positive"),
    ],
)
def test_invalid_check_settings_are_rejected(now, max_age_s, message):
    with pytest.raises(ValueError, match=message):
        classify_frame_receipt(
            received_at=10.0,
            now=now,
            max_age_s=max_age_s,
        )
@pytest.mark.parametrize("field", ["received_at", "now", "max_age_s"])
@pytest.mark.parametrize(
    "invalid",
    [
        True,
        False,
        "12",
        [],
        10**1000,
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
    ids=["true", "false", "text", "list", "huge-int", "nan", "inf", "negative-inf"],
)
def test_invalid_numeric_inputs_are_rejected(field, invalid):
    values = {"received_at": 10.0, "now": 11.0, "max_age_s": 2.0}
    values[field] = invalid

    with pytest.raises(ValueError):
        classify_frame_receipt(**values)