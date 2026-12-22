"""Interfaces coexist with Step 9/10 without telemetry or mission side effects."""

import ast
from pathlib import Path
from typing import Any, cast
from unittest.mock import MagicMock

import pytest

from autonomy.drone_controller import DroneController
from autonomy.flight_supervisor import FlightSupervisor
from autonomy.mission_coordinator import MissionCoordinator
from autonomy.mission_manager import MissionManager, MissionState
from navigation.arrival import has_reached_waypoint_with_fresh_position
from navigation.observation_adapter import position_from_report
from navigation.waypoint import Waypoint
from sensors.contracts import (
    SensorError,
    SensorIdentity,
    SensorMeasurement,
    SensorObservation,
    SensorSource,
    SensorStatus,
    sensor_availability,
)
from telemetry.flight_observation import FlightObservation, PositionSnapshot


def sample() -> SensorObservation:
    return SensorObservation(
        SensorIdentity("synthetic", "scalar", "fake"),
        10,
        SensorStatus.AVAILABLE,
        (SensorMeasurement("sample", 1, "declared-unit"),),
    )


class CachedSource:
    def __init__(self) -> None:
        self.value = sample()

    def latest_observation(self) -> SensorObservation | None:
        return self.value


def test_cached_source_preserves_mission_and_transport() -> None:
    source: SensorSource = CachedSource()
    controller = DroneController()
    connection = MagicMock()
    controller.connection = connection
    manager = MissionManager()
    manager.prepare()
    coordinator = MissionCoordinator(manager, controller, FlightSupervisor(controller))
    before = coordinator.monitoring_status
    result = sensor_availability(source.latest_observation(), now=10, max_receipt_age=1)
    assert result.available and not result.source_age_verified
    assert coordinator.monitoring_status == before
    assert manager.state is MissionState.READY
    assert connection.mock_calls == []


@pytest.mark.parametrize("status", list(SensorStatus))
def test_sensor_observations_are_not_navigation_or_safety_reports(
    status: SensorStatus,
) -> None:
    # Even locally current AVAILABLE sensor data is not a Position/SafetyReport.
    obs: Any = (
        sample()
        if status is SensorStatus.AVAILABLE
        else SensorObservation(
            sample().identity, 10, status, error=SensorError("CODE", "synthetic")
        )
    )
    with pytest.raises(ValueError):
        position_from_report(obs, 1, expected_system=1, expected_component=1, now=10)
    with pytest.raises(TypeError):
        has_reached_waypoint_with_fresh_position(obs, Waypoint(38, 29, 10), 1, 1, 1)


def test_existing_telemetry_snapshot_has_no_implicit_sensor_conversion() -> None:
    position = PositionSnapshot(38, 29, 10, 1, 1, 10)
    flight = FlightObservation(position=position)
    for value in (position, flight):
        with pytest.raises(TypeError):
            sensor_availability(cast(Any, value), now=10, max_receipt_age=1)
    assert flight.position is position and not position.source_age_verified


def test_source_exception_is_not_translated_to_available_data() -> None:
    error = RuntimeError("synthetic acquisition failure")

    class FailingSource:
        def latest_observation(self) -> SensorObservation | None:
            raise error

    source: SensorSource = FailingSource()
    with pytest.raises(RuntimeError) as caught:
        sensor_availability(source.latest_observation(), now=10, max_receipt_age=1)
    assert caught.value is error


def test_contract_module_has_no_runtime_transport_or_flight_imports() -> None:
    root = Path(__file__).resolve().parents[1]
    tree = ast.parse((root / "sensors/contracts.py").read_text())
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(item.name for item in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module)
    assert imports <= {"dataclasses", "enum", "typing", "numeric_validation"}
    assert not any(
        isinstance(node, ast.Attribute)
        and node.attr
        in {
            "recv_match",
            "mavlink_connection",
            "start_mission",
            "mark_running",
            "mark_completed",
        }
        for node in ast.walk(tree)
    )
