
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from autonomy.drone_controller import DroneController


def test_wait_until_altitude_rejects_wrong_component() -> None:
    controller = DroneController()
    connection = MagicMock()

    connection.target_system = 1
    connection.target_component = 1

    message = SimpleNamespace(
        relative_alt=10_000,
        get_srcSystem=lambda: 1,
        get_srcComponent=lambda: 42,
    )

    connection.recv_match.side_effect = [message, None]
    controller.connection = connection

    with (
        patch(
        "autonomy.drone_controller.time.monotonic",
        side_effect=[0.0, 0.5, 1.1],
    ),
    pytest.raises(TimeoutError),
    ):
        controller.wait_until_altitude(
            target_altitude=10.0,
            timeout=1.0,
        )
def test_wait_until_altitude_ignores_invalid_altitude() -> None:
    controller = DroneController()

    connection = MagicMock()
    connection.target_system = 1
    connection.target_component = 1

    invalid_message = SimpleNamespace(
        relative_alt=None,
        get_srcSystem=lambda: 1,
        get_srcComponent=lambda: 1,
    )

    connection.recv_match.side_effect = [invalid_message, None]
    controller.connection = connection

    with (
        patch(
            "autonomy.drone_controller.time.monotonic",
            side_effect=[0.0, 0.5, 1.1],
        ),
        pytest.raises(TimeoutError),
    ):
        controller.wait_until_altitude(
            target_altitude=10.0,
            timeout=1.0,
        )

@pytest.mark.parametrize(
    "invalid_timeout",
    [0, -1, float("nan"), float("inf"), float("-inf"), True],
)
def test_wait_until_altitude_rejects_invalid_timeout(
    invalid_timeout: float,
) -> None:
    controller = DroneController()
    controller.connection = MagicMock()

    with pytest.raises(
        ValueError,
        match="Timeout must be a finite positive number",
    ):
        controller.wait_until_altitude(
            target_altitude=10.0,
            timeout=invalid_timeout,
        )

    controller.connection.recv_match.assert_not_called()