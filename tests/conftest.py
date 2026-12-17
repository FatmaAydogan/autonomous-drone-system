"""Keep the automated suite isolated from live MAVLink transports."""

from unittest.mock import Mock

import pytest
from pymavlink import mavutil


@pytest.fixture(autouse=True)
def block_live_mavlink(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        mavutil,
        "mavlink_connection",
        Mock(
            side_effect=AssertionError("Live MAVLink is forbidden in automated tests.")
        ),
    )
