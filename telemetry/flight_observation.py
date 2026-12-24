"""Receive-time observations, without a claim about source generation age."""

import math
from dataclasses import dataclass

from numeric_validation import is_finite_number


@dataclass(frozen=True)
class PositionSnapshot:
    """Validated GLOBAL_POSITION_INT values; altitude is home-relative, not MSL/AGL.

    Identity, local receipt time and optional source boot time are preserved.
    Source age and GPS quality remain unverified. Constructing this value
    performs no I/O.
    """

    latitude: float
    longitude: float
    relative_altitude_m: float
    system_id: int
    component_id: int
    received_at: float
    time_boot_ms: int | None = None

    def __post_init__(self) -> None:
        for name, low, high in (
            ("latitude", -90, 90),
            ("longitude", -180, 180),
            ("relative_altitude_m", -(2**31) / 1000, (2**31 - 1) / 1000),
            ("received_at", 0, math.inf),
        ):
            value = getattr(self, name)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not is_finite_number(value)
                or not low <= value <= high
            ):
                raise ValueError(f"Invalid position {name}.")

        for value in (self.system_id, self.component_id):
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 1 <= value <= 255
            ):
                raise ValueError("Invalid position source identity.")

        if self.time_boot_ms is not None:
            if (
                isinstance(self.time_boot_ms, bool)
                or not isinstance(self.time_boot_ms, int)
                or not 0 <= self.time_boot_ms <= 2**32 - 1
            ):
                raise ValueError("Invalid position time_boot_ms.")

    @property
    def message_type(self) -> str:
        return "GLOBAL_POSITION_INT"

    @property
    def source_age_verified(self) -> bool:
        return False


@dataclass(frozen=True)
class FlightObservation:
    heartbeat_received_at: float | None = None
    flight_mode: str | None = None
    armed: bool | None = None
    position_received_at: float | None = None
    relative_altitude: float | None = None
    landed_received_at: float | None = None
    landed_state: int | None = None
    invalid_messages: int = 0
    foreign_messages: int = 0
    position: PositionSnapshot | None = None

    @property
    def source_age_verified(self) -> bool:
        return False