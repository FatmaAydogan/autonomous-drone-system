from unittest.mock import MagicMock, Mock, call

import pytest

from navigation.position import Position
from simulation import check_sitl_position as demo


def target_options(latitude="38", altitude="5"):
    return [
        "--target", latitude, "29", altitude,
        "--horizontal-tolerance-m", "1",
        "--altitude-tolerance-m", "0.5",
        "--max-age-s", "1",
    ]


@pytest.fixture
def sitl(monkeypatch):
    clock = [10.0]
    monkeypatch.setattr(
        "navigation.position.time.monotonic",
        lambda: clock[0],
    )
    position = Position(38.0, 29.0, 5.0)

    heartbeat = MagicMock()
    heartbeat.get_srcSystem.return_value = 1
    heartbeat.get_srcComponent.return_value = 1

    connection = MagicMock()
    connection.wait_heartbeat.return_value = heartbeat

    connect = Mock(return_value=connection)
    reader = Mock(return_value=position)
    monkeypatch.setattr(demo.mavutil, "mavlink_connection", connect)
    monkeypatch.setattr(demo, "read_position", reader)

    return clock, connection, connect, reader


@pytest.mark.parametrize(
    ("latitude", "altitude", "expected"),
    [
        ("38", "5", True),
        ("38.001", "5", False),
        ("38", "7", False),
    ],
)
def test_target_proximity_uses_both_tolerances(
    sitl, capsys, latitude, altitude, expected
):
    _, connection, connect, reader = sitl

    demo.main(target_options(latitude, altitude))

    output = capsys.readouterr()
    lines = output.out.splitlines()
    assert f"Target proximity: {expected}" in lines
    assert lines[-1] == (
        "Proximity is not confirmed arrival or flight permission."
    )
    assert output.err == ""
    connect.assert_called_once_with(demo.SITL_CONNECTION_STRING)
    reader.assert_called_once_with(connection, timeout=5.0)
    assert connection.target_system == 1
    assert connection.target_component == 1
    assert connection.mock_calls == [
        call.wait_heartbeat(timeout=15),
        call.wait_heartbeat().get_srcSystem(),
        call.wait_heartbeat().get_srcComponent(),
        call.close(),
    ]


def test_stale_position_is_not_reported_as_proximity(sitl, capsys):
    clock, connection, _, _ = sitl
    clock[0] = 12.0

    demo.main(target_options())

    lines = capsys.readouterr().out.splitlines()
    assert "Target proximity: unavailable (stale position)" in lines
    assert "Target proximity: True" not in lines
    assert "Target proximity: False" not in lines
    connection.close.assert_called_once()


def test_position_expiring_during_calculation_is_not_used(
    sitl, monkeypatch, capsys
):
    clock, connection, _, _ = sitl

    def slow_proximity(**options):
        clock[0] = 12.0
        return True

    monkeypatch.setattr(demo, "has_reached_waypoint", slow_proximity)

    demo.main(target_options())

    lines = capsys.readouterr().out.splitlines()
    assert "Target proximity: unavailable (stale position)" in lines
    assert "Target proximity: True" not in lines
    assert "Target proximity: False" not in lines
    connection.close.assert_called_once()


@pytest.mark.parametrize(
    "options",
    [
        ["--target", "38", "29", "5"],
        ["--max-age-s", "1"],
        target_options() + ["--max-age-s", "0"],
        target_options() + ["--horizontal-tolerance-m", "nan"],
        target_options() + ["--altitude-tolerance-m", "inf"],
        target_options(latitude="nan"),
        target_options(latitude="91"),
    ],
)
def test_invalid_options_fail_before_connection(sitl, options):
    _, _, connect, reader = sitl

    with pytest.raises(SystemExit) as error:
        demo.main(options)

    assert error.value.code == 2
    connect.assert_not_called()
    reader.assert_not_called()


def test_target_position_timeout_closes_connection(sitl):
    _, connection, _, reader = sitl
    reader.side_effect = TimeoutError("No position received.")

    with pytest.raises(TimeoutError, match="No position"):
        demo.main(target_options())

    connection.close.assert_called_once()