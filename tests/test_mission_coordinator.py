from unittest.mock import MagicMock

import pytest

from autonomy.mission_coordinator import MissionCoordinator
from autonomy.mission_manager import MissionManager, MissionState


def test_successful_mission_preparation() -> None:
    manager = MissionManager()
    controller = MagicMock()

    controller.connect.return_value = True
    controller.verify_sitl.return_value = True
    controller.check_preflight_state.return_value = True

    coordinator = MissionCoordinator(manager, controller)

    result = coordinator.prepare_mission()

    assert result is MissionState.READY
    assert manager.state is MissionState.READY

    controller.connect.assert_called_once()
    controller.verify_sitl.assert_called_once()
    controller.check_preflight_state.assert_called_once()


@pytest.mark.parametrize(
    "failed_method",
    [
        "connect",
        "verify_sitl",
        "check_preflight_state",
    ],
)
def test_preparation_failure(
    failed_method: str,
) -> None:
    manager = MissionManager()
    controller = MagicMock()

    controller.connect.return_value = True
    controller.verify_sitl.return_value = True
    controller.check_preflight_state.return_value = True

    getattr(controller, failed_method).side_effect = RuntimeError(
        "Simulated preflight failure"
    )

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(RuntimeError):
        coordinator.prepare_mission()

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason == "Simulated preflight failure"

def test_preparation_accepts_successful_connect_without_return_value() -> None:
    manager = MissionManager()
    controller = MagicMock()

    controller.connect.return_value = None
    controller.verify_sitl.return_value = True
    controller.check_preflight_state.return_value = True

    coordinator = MissionCoordinator(manager, controller)

    result = coordinator.prepare_mission()

    assert result is MissionState.READY
    assert manager.state is MissionState.READY

    controller.connect.assert_called_once()
    controller.verify_sitl.assert_called_once()
    controller.check_preflight_state.assert_called_once()

@pytest.mark.parametrize(
    ("failed_method", "invalid_result"),
    [
        ("verify_sitl", False),
        ("verify_sitl", None),
        ("check_preflight_state", False),
        ("check_preflight_state", None),
    ],
)
def test_preparation_rejects_unconfirmed_checks(
    failed_method: str,
    invalid_result: object,
) -> None:
    manager = MissionManager()
    controller = MagicMock()

    controller.connect.return_value = None
    controller.verify_sitl.return_value = True
    controller.check_preflight_state.return_value = True

    getattr(controller, failed_method).return_value = invalid_result

    coordinator = MissionCoordinator(manager, controller)

    with pytest.raises(RuntimeError):
        coordinator.prepare_mission()

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason is not None
