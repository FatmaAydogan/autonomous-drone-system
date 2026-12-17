from unittest.mock import MagicMock, patch

import pytest

from autonomy.drone_controller import main


@pytest.fixture
def mock_drone() -> MagicMock:
    drone = MagicMock()

    drone.verify_sitl.return_value = True
    drone.check_preflight_state.return_value = True
    drone.get_flight_mode.side_effect = ["STABILIZE", "GUIDED"]
    drone.set_flight_mode.return_value = True
    drone.arm.return_value = True
    drone.takeoff.return_value = True
    drone.wait_until_altitude.return_value = True
    drone.land.return_value = True
    drone.wait_until_landed.return_value = True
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


@pytest.mark.parametrize(
    "method",
    ["arm", "takeoff", "wait_until_altitude", "land", "wait_until_landed"],
)
def test_main_rejects_unconfirmed_flight_results(
    mock_drone: MagicMock,
    capsys: pytest.CaptureFixture[str],
    method: str,
) -> None:
    getattr(mock_drone, method).return_value = False
    with (
        patch("autonomy.drone_controller.DroneController", return_value=mock_drone),
        patch("builtins.input", return_value="TAKEOFF"),
    ):
        main()
    mock_drone.recover_landing.assert_called_once_with(timeout=60.0)
    assert "Autonomous flight test completed!" not in capsys.readouterr().out


@pytest.mark.parametrize("method", ["verify_sitl", "check_preflight_state", "set_flight_mode"])
def test_main_rejects_unconfirmed_checks_before_arming(
    mock_drone: MagicMock, method: str
) -> None:
    getattr(mock_drone, method).return_value = False
    with (
        patch("autonomy.drone_controller.DroneController", return_value=mock_drone),
        patch("builtins.input", return_value="TAKEOFF"),
    ):
        main()
    mock_drone.arm.assert_not_called()
    mock_drone.takeoff.assert_not_called()
    mock_drone.recover_landing.assert_not_called()


def test_main_leaves_post_takeoff_rtl_to_recovery(mock_drone: MagicMock) -> None:
    mock_drone.get_flight_mode.side_effect = ["STABILIZE", "RTL"]
    with (
        patch("autonomy.drone_controller.DroneController", return_value=mock_drone),
        patch("builtins.input", return_value="TAKEOFF"),
    ):
        main()
    mock_drone.land.assert_not_called()
    mock_drone.set_flight_mode.assert_called_once_with("GUIDED")
    mock_drone.recover_landing.assert_called_once_with(timeout=60.0)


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
