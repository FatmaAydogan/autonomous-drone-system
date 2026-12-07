from unittest.mock import MagicMock, patch

import pytest

from autonomy.drone_controller import main


@pytest.fixture
def mock_drone() -> MagicMock:
    drone = MagicMock()

    drone.get_flight_mode.return_value = "STABILIZE"
    drone.recover_landing.return_value = True

    return drone


def test_main_calls_recovery_after_takeoff_failure(
    mock_drone: MagicMock,
) -> None:
    mock_drone.takeoff.side_effect = RuntimeError(
        "Takeoff command failed."
    )

    with (
        patch(
            "autonomy.drone_controller.DroneController",
            return_value=mock_drone,
        ),
        patch("builtins.input", return_value="TAKEOFF"),
    ):
        main()

    mock_drone.recover_landing.assert_called_once_with(
        timeout=60.0
    )


def test_main_skips_recovery_when_cancelled(
    mock_drone: MagicMock,
) -> None:
    with (
        patch(
            "autonomy.drone_controller.DroneController",
            return_value=mock_drone,
        ),
        patch("builtins.input", return_value="CANCEL"),
    ):
        main()

    mock_drone.arm.assert_not_called()
    mock_drone.takeoff.assert_not_called()
    mock_drone.recover_landing.assert_not_called()


def test_main_skips_recovery_after_successful_landing(
    mock_drone: MagicMock,
) -> None:
    with (
        patch(
            "autonomy.drone_controller.DroneController",
            return_value=mock_drone,
        ),
        patch("builtins.input", return_value="TAKEOFF"),
    ):
        main()

    mock_drone.land.assert_called_once()
    mock_drone.wait_until_landed.assert_called_once_with(
        timeout=60.0
    )
    mock_drone.recover_landing.assert_not_called()


def test_main_calls_recovery_after_keyboard_interrupt(
    mock_drone: MagicMock,
) -> None:
    mock_drone.takeoff.side_effect = KeyboardInterrupt()

    with (
        patch(
            "autonomy.drone_controller.DroneController",
            return_value=mock_drone,
        ),
        patch("builtins.input", return_value="TAKEOFF"),
    ):
        main()

    mock_drone.recover_landing.assert_called_once_with(
        timeout=60.0
    )


def test_main_calls_recovery_after_arming_failure(
    mock_drone: MagicMock,
) -> None:
    mock_drone.arm.side_effect = TimeoutError(
        "Arming could not be confirmed."
    )

    with (
        patch(
            "autonomy.drone_controller.DroneController",
            return_value=mock_drone,
        ),
        patch("builtins.input", return_value="TAKEOFF"),
    ):
        main()

    mock_drone.recover_landing.assert_called_once_with(
        timeout=60.0
    )


def test_main_reports_recovery_failure(
    mock_drone: MagicMock,
    capsys: pytest.CaptureFixture[str],
) -> None:
    mock_drone.takeoff.side_effect = RuntimeError(
        "Takeoff failed."
    )

    mock_drone.recover_landing.side_effect = TimeoutError(
        "Landing could not be confirmed."
    )

    with (
        patch(
            "autonomy.drone_controller.DroneController",
            return_value=mock_drone,
        ),
        patch("builtins.input", return_value="TAKEOFF"),
    ):
        main()

    output = capsys.readouterr().out

    mock_drone.recover_landing.assert_called_once_with(
        timeout=60.0
    )

    assert "Flight recovery failed" in output
    assert "without confirmed landing" in output
    assert "Flight recovery confirmed." not in output


def test_main_rejects_false_recovery_result(
    mock_drone: MagicMock,
    capsys: pytest.CaptureFixture[str],
) -> None:
    mock_drone.takeoff.side_effect = RuntimeError(
        "Takeoff failed."
    )

    mock_drone.recover_landing.return_value = False

    with (
        patch(
            "autonomy.drone_controller.DroneController",
            return_value=mock_drone,
        ),
        patch("builtins.input", return_value="TAKEOFF"),
    ):
        main()

    output = capsys.readouterr().out

    assert "without confirmed landing" in output
    assert "Flight recovery confirmed." not in output