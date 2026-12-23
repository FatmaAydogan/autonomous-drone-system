
from dataclasses import dataclass
from typing import Literal
from numeric_validation import is_finite_number

def classify_frame_receipt(
    *,
    received_at: float | None,
    now: float,
    max_age_s: float,
) -> Literal["available", "stale", "missing"]:
    """Classify an example frame using its local receipt time."""
    if not is_finite_number(now):
        raise ValueError("Check time must be finite")

    if not is_finite_number(max_age_s) or max_age_s <= 0:
        raise ValueError("Maximum age must be finite and positive")
    if received_at is None:
        return "missing"

    if not is_finite_number(received_at):
        raise ValueError("Receipt time must be finite")

    age_s = now - received_at
    if age_s < 0:
        raise ValueError("Receipt time cannot be in the future")

    if age_s > max_age_s:
        return "stale"

    return "available"

@dataclass(frozen=True)
class ExampleFrame:
    """Keep synthetic image data together with its local receipt time."""

    image_data: bytes
    received_at: float
    dimensions: tuple[int, int] | None = None

    def status(
        self, *, now: float, max_age_s: float
    ) -> Literal["available", "stale", "missing"]:
        return classify_frame_receipt(
            received_at=self.received_at,
            now=now,
            max_age_s=max_age_s,
        )
