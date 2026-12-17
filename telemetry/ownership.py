"""Non-blocking ownership for cooperating readers of one MAVLink transport."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import wraps
from threading import RLock
from typing import Concatenate, ParamSpec, Protocol, TypeVar


class TelemetryBusyError(RuntimeError):
    """Another operation owns the telemetry stream; no command may be sent."""


class TelemetryOwnership:
    def __init__(self) -> None:
        self._lock = RLock()
        self._owner: str | None = None
        self._depth = 0

    @contextmanager
    def claim(self, owner: str) -> Iterator[None]:
        if not self._lock.acquire(blocking=False):
            raise TelemetryBusyError("Telemetry is owned by another operation.")
        try:
            if self._owner is not None and self._owner != owner:
                raise TelemetryBusyError(f"Telemetry is owned by {self._owner}.")
            self._owner = owner
            self._depth += 1
            try:
                yield
            finally:
                self._depth -= 1
                if self._depth == 0:
                    self._owner = None
        finally:
            self._lock.release()


class HasTelemetryOwnership(Protocol):
    telemetry_access: TelemetryOwnership


Owner = TypeVar("Owner", bound=HasTelemetryOwnership)
Parameters = ParamSpec("Parameters")
Result = TypeVar("Result")


def telemetry_operation(
    operation: Callable[Concatenate[Owner, Parameters], Result],
) -> Callable[Concatenate[Owner, Parameters], Result]:
    @wraps(operation)
    def owned(
        self: Owner, *args: Parameters.args, **kwargs: Parameters.kwargs
    ) -> Result:
        with self.telemetry_access.claim("controller"):
            return operation(self, *args, **kwargs)

    return owned
