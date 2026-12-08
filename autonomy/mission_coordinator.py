from typing import Protocol

from autonomy.mission_manager import MissionManager, MissionState


class PreflightController(Protocol):
    def connect(self) -> object: ...

    def verify_sitl(self) -> object: ...

    def check_preflight_state(self) -> object: ...

    def set_flight_mode(
        self,
        mode: str,
        timeout: float = 10.0,
    ) -> bool: ...


class MissionCoordinator:
    def __init__(
        self,
        manager: MissionManager,
        controller: PreflightController,
    ) -> None:
        self._manager = manager
        self._controller = controller

    def prepare_mission(self) -> MissionState:
        self._manager.prepare()

        try:
            self._controller.connect()

            if self._controller.verify_sitl() is not True:
                raise RuntimeError("SITL environment not confirmed.")

            if self._controller.check_preflight_state() is not True:
                raise RuntimeError("Preflight state not confirmed.")

        except Exception as error:
            reason = str(error).strip() or type(error).__name__
            self._manager.fail(reason)
            raise

        return self._manager.state

    def start_mission(self) -> MissionState:
        if self._manager.state is not MissionState.READY:
            raise RuntimeError(
                "Mission can only start from READY.")

        reason = "Mission execution is not implemented yet."
        self._manager.fail(reason)
        raise NotImplementedError(reason)