from typing import Literal


def classify_frame_receipt(
    *,
    received_at: float | None,
    now: float,
    max_age_s: float,
) -> Literal["available", "stale", "missing"]:
    """Classify an example frame using its local receipt time."""
    if received_at is None:
        return "missing"

    age_s = now - received_at
    if age_s > max_age_s:
        return "stale"

    return "available"
