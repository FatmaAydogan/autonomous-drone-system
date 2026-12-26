"""Safe numeric and lifecycle regressions with fake connections only."""

from dataclasses import replace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from autonomy.drone_controller import DroneController, validate_positive_number
from autonomy.flight_supervisor import FlightSupervisor, SafetyEvent
from autonomy.mission_coordinator import (
    MissionCancellationRequested,
    MissionCoordinator,
    MonitoringConfig,
)
from autonomy.mission_manager import MissionManager, MissionState
from telemetry.flight_observation import FlightObservation


@pytest.mark.parametrize("bad", [10**1000, -(10**1000)])
def test_huge_start_altitude_rejected_before_any_command(bad: int) -> None:
    manager = MissionManager()
    manager.prepare()
    controller = MagicMock()
    coordinator = MissionCoordinator(manager, controller)
    with pytest.raises(ValueError, match="finite positive"):
        coordinator.start_mission(bad)
    assert manager.state is MissionState.READY and controller.mock_calls == []


@pytest.mark.parametrize(
    "field",
    [
        "observation_interval",
        "observation_timeout",
        "max_schedule_lateness",
        "max_report_age",
    ],
)
@pytest.mark.parametrize("bad", [10**1000, -(10**1000)])
def test_monitoring_config_normalizes_numeric_overflow(field: str, bad: int) -> None:
    with pytest.raises(ValueError, match=field):
        replace(MonitoringConfig(1, 0.25, 0.25, 2), **{field: bad})


@pytest.mark.parametrize("bad", [10**1000, -(10**1000)])
def test_duration_validation_never_reads_source_on_overflow(bad: int) -> None:
    source = MagicMock()
    with pytest.raises(ValueError):
        FlightSupervisor(source, max_age=bad)
    supervisor = FlightSupervisor(source)
    with pytest.raises(ValueError):
        supervisor.observe(timeout=bad)
    assert source.mock_calls == []
    with pytest.raises(ValueError):
        validate_positive_number(bad, "Synthetic value")


@pytest.mark.parametrize(
    "method,args",
    [
        ("get_flight_mode", ()),
        ("is_armed", ()),
        ("set_flight_mode", ("GUIDED",)),
        ("wait_until_altitude", (5,)),
        ("wait_until_landed", ()),
        ("recover_landing", ()),
        ("observe_flight", ()),
    ],
)
@pytest.mark.parametrize("bad", [10**1000, -(10**1000)])
def test_driver_timeout_overflow_rejected_without_fake_mavlink_io(
    method: str, args: tuple[Any, ...], bad: int
) -> None:
    connection = MagicMock()
    controller = DroneController()
    controller.connection = connection
    with pytest.raises(ValueError):
        getattr(controller, method)(*args, timeout=bad)
    assert connection.mock_calls == []


@pytest.mark.parametrize(
    "field", ["heartbeat_received_at", "position_received_at", "relative_altitude"]
)
@pytest.mark.parametrize("bad", [10**1000, -(10**1000)])
def test_supervisor_classifies_overflow_as_invalid_telemetry(
    field: str, bad: int
) -> None:
    source = MagicMock()
    changes: dict[str, Any] = {field: bad}
    source.observe_flight.return_value = replace(
        FlightObservation(10, "GUIDED", True, 10, 5), **changes
    )
    value = FlightSupervisor(source, clock=lambda: 10).observe()
    assert SafetyEvent.INVALID_TELEMETRY in value.events
    assert SafetyEvent.OBSERVER_ERROR not in value.events
    assert value.operator_intervention_required


def test_shutdown_during_logical_prepare_prevents_even_connection_io() -> None:
    manager = MissionManager()
    controller = MagicMock()
    coordinator = MissionCoordinator(manager, controller)
    original = manager.prepare

    def prepare_then_stop() -> None:
        original()
        coordinator.shutdown()

    with (
        patch.object(manager, "prepare", side_effect=prepare_then_stop),
        pytest.raises(MissionCancellationRequested),
    ):
        coordinator.prepare_mission()
    assert controller.mock_calls == []
    assert manager.state is MissionState.CANCELLED
    assert coordinator.cancellation_requested
