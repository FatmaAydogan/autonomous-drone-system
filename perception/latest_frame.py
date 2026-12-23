import time
from typing import Literal
from numeric_validation import is_finite_number
from perception.camera_frame_status import ExampleFrame, classify_frame_receipt


class LatestFrame:
    """Keep the most recently supplied example frame."""

    def __init__(self) -> None:
        self._frame: ExampleFrame | None = None

    def update(self, frame: ExampleFrame, *, now: float | None = None) -> None:
        current = time.monotonic() if now is None else now

        if not is_finite_number(current):
            raise ValueError("Check time must be finite")
        if not is_finite_number(frame.received_at):
            raise ValueError("Receipt time must be finite")
        if frame.received_at > current:
            raise ValueError("Receipt time cannot be in the future")

        if self._frame is not None and frame.received_at < self._frame.received_at:
            return

        self._frame = frame

    def status(
        self, *, now: float, max_age_s: float
    ) -> Literal["available", "stale", "missing"]:
        received_at = None if self._frame is None else self._frame.received_at
        return classify_frame_receipt(
            received_at=received_at,
            now=now,
            max_age_s=max_age_s,
        )
    def get_fresh_frame(self, *, now: float, max_age_s: float) -> ExampleFrame | None:
        """Return the stored frame only while its receipt time is fresh."""
        if self.status(now=now, max_age_s=max_age_s) == "available":
            return self._frame
        return None