from enum import Enum, auto


class MissionState(Enum):
    IDLE = auto()
    READY = auto()
    RUNNING = auto()
    COMPLETED = auto()
    FAILED = auto()
    CANCELLED = auto()


class MissionManager:
    def __init__(self) -> None:
        self._state = MissionState.IDLE
        self._failure_reason: str | None = None

    @property
    def state(self) -> MissionState:
        return self._state
    @property
    def failure_reason(self) -> str | None:
        return self._failure_reason

    def prepare(self) -> None:
        if self._state is not MissionState.IDLE:
            raise RuntimeError(
                "Mission can only be prepared from IDLE."
            )

        self._state = MissionState.READY

    def start(self) -> None:
        if self._state is not MissionState.READY:
            raise RuntimeError(
                "Mission can only start from READY."
            )

        self._state = MissionState.RUNNING

    def complete(self) -> None:
        if self._state is not MissionState.RUNNING:
            raise RuntimeError(
                "Mission can only complete from RUNNING."
            )

        self._state = MissionState.COMPLETED

    def fail(self, reason: str) -> None:
        if self._state not in (
            MissionState.READY,
            MissionState.RUNNING,
        ):
            raise RuntimeError(
            "Mission can only fail from READY or RUNNING."
            )

        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(
                "Failure reason must be a non-empty string."
            )

        self._failure_reason = reason.strip()
        self._state = MissionState.FAILED

    def cancel(self) -> None:
        """Record cancellation only; this does not control or recover the vehicle."""
        if self._state not in (
            MissionState.READY,
            MissionState.RUNNING,
        ):
            raise RuntimeError(
                "Mission can only be cancelled from READY or Running."
            )

        self._state = MissionState.CANCELLED
