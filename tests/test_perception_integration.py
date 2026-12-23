"""Passive end-to-end snapshots cannot bypass monitoring or flight authority."""

import ast
from collections.abc import Iterator
from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import Any, cast
from unittest.mock import MagicMock, patch

import pytest

from autonomy.flight_supervisor import FlightSupervisor
from autonomy.mission_coordinator import MissionCoordinator, MonitoringConfig
from autonomy.mission_manager import MissionManager, MissionState
from navigation.arrival import has_reached_waypoint_with_fresh_position
from navigation.observation_adapter import position_from_report
from navigation.runtime_availability import navigation_availability
from navigation.waypoint import Waypoint
from perception.contracts import (
    PerceptionResult,
    ProcessingMetadata,
    perception_availability,
)
from sensors.adapters import position_snapshot_to_sensor
from sensors.contracts import SensorError, SensorMeasurement, SensorStatus
from telemetry.flight_observation import FlightObservation, PositionSnapshot
from telemetry.ownership import TelemetryOwnership

Runtime = tuple[
    MissionManager, MagicMock, MissionCoordinator, list[float], TelemetryOwnership
]


@pytest.fixture
def runtime() -> Iterator[Runtime]:
    clock = [10.0]
    ownership = TelemetryOwnership()
    manager = MissionManager()
    manager.prepare()
    source = MagicMock()

    def observe(timeout: float) -> FlightObservation:
        with ownership.claim("observer"):
            now = clock[0]
            return FlightObservation(
                now,
                "GUIDED",
                True,
                now,
                10,
                position=PositionSnapshot(38, 29, 10, 1, 1, now),
            )

    source.observe_flight.side_effect = observe
    coordinator = MissionCoordinator(
        manager, source, FlightSupervisor(source, clock=lambda: clock[0])
    )
    with patch(
        "autonomy.mission_coordinator.time.monotonic", side_effect=lambda: clock[0]
    ):
        coordinator.start_monitoring(MonitoringConfig(1, 0.25, 0.25, 2))
        coordinator.monitoring_tick()
        yield manager, source, coordinator, clock, ownership


def derive(snapshot: PositionSnapshot, now: float) -> PerceptionResult:
    # Synthetic declared output only: no inference or calibrated confidence.
    return PerceptionResult(
        "synthetic-result",
        SensorStatus.AVAILABLE,
        ProcessingMetadata("synthetic-processor", now, now),
        (position_snapshot_to_sensor(snapshot, sensor_id="position"),),
        (SensorMeasurement("synthetic-output", 1, "declared-unit"),),
    )


def snapshot_of(coordinator: MissionCoordinator) -> PositionSnapshot:
    report = coordinator.monitoring_status.last_report
    assert report is not None and report.observation is not None
    assert report.observation.position is not None
    return report.observation.position


def test_actual_monitoring_snapshot_to_sensor_and_perception_has_no_io_or_transition(
    runtime: Runtime,
) -> None:
    manager, source, coordinator, clock, _ = runtime
    original = snapshot_of(coordinator)
    before = coordinator.monitoring_status
    calls = list(source.mock_calls)
    result = derive(original, clock[0])
    availability = perception_availability(
        result, now=clock[0], max_receipt_age=2, max_result_age=1
    )
    assert availability.available and not availability.source_age_verified
    assert coordinator.monitoring_status == before
    assert source.mock_calls == calls
    assert manager.state is MissionState.READY
    assert (
        original.latitude,
        original.longitude,
        original.relative_altitude_m,
        original.received_at,
    ) == (38, 29, 10, 10)
    with pytest.raises(FrozenInstanceError):
        cast(Any, original).latitude = 0


@pytest.mark.parametrize("fault", ["connection", "ownership", "cancel", "shutdown"])
def test_current_perception_never_bypasses_runtime_fault_or_lifecycle(
    runtime: Runtime, fault: str
) -> None:
    manager, source, coordinator, clock, ownership = runtime
    original = snapshot_of(coordinator)
    clock[0] = 11
    if fault == "connection":
        source.observe_flight.side_effect = ConnectionError("synthetic loss")
        coordinator.monitoring_tick()
    elif fault == "ownership":
        with ownership.claim("other-owner"):
            coordinator.monitoring_tick()
    elif fault == "cancel":
        coordinator.cancel_mission()
    else:
        coordinator.shutdown()
    before = coordinator.monitoring_status
    calls = list(source.mock_calls)
    # A past input can still be receipt-current without granting runtime authority.
    value = derive(original, clock[0])
    assert perception_availability(
        value, now=clock[0], max_receipt_age=2, max_result_age=1
    ).available
    navigation = navigation_availability(
        coordinator, 2, expected_system=1, expected_component=1
    )
    assert not navigation.available and navigation.position is None
    assert coordinator.monitoring_status == before
    assert source.mock_calls == calls
    assert manager.state not in (MissionState.RUNNING, MissionState.COMPLETED)


def test_healthy_new_data_cannot_acknowledge_prior_operator_intervention(
    runtime: Runtime,
) -> None:
    manager, source, coordinator, clock, _ = runtime
    original_observe = source.observe_flight.side_effect
    source.observe_flight.side_effect = ConnectionError("synthetic loss")
    clock[0] = 11
    coordinator.monitoring_tick()
    source.observe_flight.side_effect = original_observe
    clock[0] = 12
    coordinator.monitoring_tick()
    original = snapshot_of(coordinator)
    before = coordinator.monitoring_status
    calls = list(source.mock_calls)
    assert before.intervention_pending
    assert perception_availability(
        derive(original, 12), now=12, max_receipt_age=1, max_result_age=1
    ).available
    navigation = navigation_availability(
        coordinator, 1, expected_system=1, expected_component=1
    )
    assert not navigation.available and navigation.reason == "OPERATOR_INTERVENTION"
    assert coordinator.monitoring_status == before and source.mock_calls == calls
    assert manager.state is MissionState.READY


@pytest.mark.parametrize("status", list(SensorStatus))
def test_derived_results_cannot_be_passed_as_navigation_reports(
    status: SensorStatus,
) -> None:
    value: Any = derive(PositionSnapshot(38, 29, 10, 1, 1, 10), 10)
    if status is not SensorStatus.AVAILABLE:
        value = PerceptionResult(
            "rejected",
            status,
            ProcessingMetadata("processor", None, None),
            error=SensorError("CODE", "synthetic failure"),
        )
    with pytest.raises(ValueError):
        position_from_report(value, 1, expected_system=1, expected_component=1, now=10)
    with pytest.raises(TypeError):
        has_reached_waypoint_with_fresh_position(value, Waypoint(38, 29, 10), 1, 1, 1)


def test_no_new_transport_calls_threads_or_active_import_connections() -> None:
    root = Path(__file__).resolve().parents[1]
    # These passive interfaces must not acquire data or control the vehicle.
    new_paths = [
        root / "perception/__init__.py",
        root / "perception/contracts.py",
        root / "sensors/adapters.py",
    ]
    for path in new_paths:
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                assert node.func.attr not in {
                    "recv_match",
                    "mavlink_connection",
                    "start_mission",
                    "mark_running",
                    "mark_completed",
                    "command_long_send",
                    "set_mode_send",
                }
            if isinstance(node, ast.While):
                pytest.fail(
                    "No processing or acquisition loop is allowed in interface modules"
                )
            if isinstance(node, ast.Import):
                assert not any(
                    item.name.split(".")[0]
                    in {"threading", "socket", "cv2", "pymavlink"}
                    for item in node.names
                )
    # None of the active application modules are connected to the new adapters.
    for path in (root / "autonomy").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(("perception", "sensors"))
