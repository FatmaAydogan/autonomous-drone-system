"""Receive-time observations, without a claim about source generation age."""

from dataclasses import dataclass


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

    @property
    def source_age_verified(self) -> bool:
        return False
