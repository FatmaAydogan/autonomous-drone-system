"""Step 12 passive envelopes preserve actual monitoring and ownership boundaries."""

import ast
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from autonomy.flight_supervisor import FlightSupervisor
from autonomy.mission_coordinator import MissionCoordinator, MonitoringConfig
from autonomy.mission_manager import MissionManager, MissionState
from landing_interfaces.contracts import (
    DockReport,
    LandingTargetReport,
    dock_availability,
    landing_target_availability,
)
from landing_interfaces.exchange import (
    ClockDomain,
    DeclaredDock,
    DeclaredTarget,
    MeasurementSpec,
    ObservationContract,
    ReferenceFrame,
    ResultContract,
    dock_data_availability,
    target_data_availability,
)
from navigation.runtime_availability import navigation_availability
from perception.contracts import PerceptionResult, ProcessingMetadata
from sensors.adapters import position_snapshot_to_sensor
from sensors.contracts import SensorMeasurement, SensorStatus
from telemetry.flight_observation import FlightObservation, PositionSnapshot
from telemetry.ownership import TelemetryOwnership


@pytest.mark.parametrize(
    "fault", [None, "connection", "ownership", "cancel", "shutdown", "prior-error"]
)
def test_passive_reports_cannot_restore_runtime_or_acknowledge_incidents(
    fault: str | None,
) -> None:
    clock = [10.0]
    ownership = TelemetryOwnership()
    manager = MissionManager()
    manager.prepare()
    controller = MagicMock()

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

    controller.observe_flight.side_effect = observe
    coordinator = MissionCoordinator(
        manager, controller, FlightSupervisor(controller, clock=lambda: clock[0])
    )
    with patch(
        "autonomy.mission_coordinator.time.monotonic", side_effect=lambda: clock[0]
    ):
        coordinator.start_monitoring(MonitoringConfig(1, 0.25, 0.25, 2))
        coordinator.monitoring_tick()
        current_report = coordinator.monitoring_status.last_report
        assert current_report is not None and current_report.observation is not None
        snapshot = current_report.observation.position
        assert snapshot is not None
        # Synthetic scalar output exercises the interface, not landing sensing.
        input_observation = position_snapshot_to_sensor(snapshot, sensor_id="position")
        result = PerceptionResult(
            "synthetic-result",
            SensorStatus.AVAILABLE,
            ProcessingMetadata("synthetic-processor", 10, 10),
            (input_observation,),
            (SensorMeasurement("synthetic-output", 1, "declared-unit"),),
        )
        target = LandingTargetReport("target", "synthetic-frame", result)
        dock = DockReport("dock", input_observation)
        local_clock = ClockDomain("synthetic-local", "test-session")
        source_contract = ObservationContract(
            input_observation.identity,
            local_clock,
            tuple(
                MeasurementSpec(item.name, item.unit)
                for item in input_observation.measurements
            ),
        )
        target_contract = ResultContract(
            ReferenceFrame(
                "synthetic-frame",
                "synthetic-definition-v1",
                "synthetic-origin",
                ("declared-axis",),
            ),
            local_clock,
            (MeasurementSpec("synthetic-output", "declared-unit"),),
            (source_contract,),
        )
        clock[0] = 11
        if fault in ("connection", "prior-error"):
            controller.observe_flight.side_effect = ConnectionError("synthetic failure")
            coordinator.monitoring_tick()
            if fault == "prior-error":
                controller.observe_flight.side_effect = observe
                clock[0] = 12
                coordinator.monitoring_tick()
                assert coordinator.monitoring_status.intervention_pending
        elif fault == "ownership":
            with ownership.claim("other-owner"):
                coordinator.monitoring_tick()
        elif fault == "cancel":
            coordinator.cancel_mission()
        elif fault == "shutdown":
            coordinator.shutdown()

        before = coordinator.monitoring_status
        calls = list(controller.mock_calls)
        flags: dict[str, Any] = {
            "cancelled": fault == "cancel",
            "shutdown": fault == "shutdown",
        }
        # Holding ownership prevents any hidden competing reader in this path.
        with ownership.claim("test-owner"):
            assessed_target = landing_target_availability(
                target,
                expected_target_id="target",
                expected_frame_id="synthetic-frame",
                expected_processor_id="synthetic-processor",
                expected_sources=(input_observation.identity,),
                now=clock[0],
                max_receipt_age=3,
                max_result_age=3,
                **flags,
            )
            assessed_dock = dock_availability(
                dock,
                enabled=True,
                expected_dock_id="dock",
                expected_identity=input_observation.identity,
                now=clock[0],
                max_receipt_age=3,
                **flags,
            )
            strict_target = target_data_availability(
                DeclaredTarget(target, target_contract),
                expected=target_contract,
                expected_target_id="target",
                expected_processor_id="synthetic-processor",
                now_clock=local_clock,
                now=clock[0],
                max_receipt_age=3,
                max_result_age=3,
                **flags,
            )
            strict_dock = dock_data_availability(
                DeclaredDock(dock, source_contract),
                expected=source_contract,
                expected_dock_id="dock",
                enabled=True,
                now_clock=local_clock,
                now=clock[0],
                max_receipt_age=3,
                **flags,
            )
        assert strict_target.available == assessed_target.available
        assert strict_dock.available == assessed_dock.available
        assert assessed_target.available == (fault not in ("cancel", "shutdown"))
        assert assessed_dock.available == assessed_target.available
        nav = navigation_availability(
            coordinator, 3, expected_system=1, expected_component=1
        )
        assert nav.available == (fault is None)
        assert coordinator.monitoring_status == before
        assert controller.mock_calls == calls
        assert manager.state not in (MissionState.RUNNING, MissionState.COMPLETED)


def test_sources_have_no_io_imports_commands_clock_sampling_or_background_workers() -> (
    None
):
    root = Path(__file__).resolve().parents[1]
    allowed_imports = {
        "dataclasses",
        "landing_interfaces.contracts",
        "typing",
        "perception.contracts",
        "sensors.contracts",
    }
    forbidden_calls = {
        "open",
        "eval",
        "exec",
        "__import__",
        "recv_match",
        "mavlink_connection",
        "command_long_send",
        "set_mode_send",
        "start",
        "sleep",
        "monotonic",
        "start_mission",
        "mark_running",
        "mark_completed",
        "arm",
        "takeoff",
        "land",
    }
    for path in (root / "landing_interfaces").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                assert all(item.name in allowed_imports for item in node.names)
            elif isinstance(node, ast.ImportFrom):
                assert node.module in allowed_imports
            elif isinstance(node, ast.Call):
                name = (
                    node.func.id
                    if isinstance(node.func, ast.Name)
                    else getattr(node.func, "attr", None)
                )
                assert name not in forbidden_calls
            elif isinstance(node, (ast.While, ast.AsyncFunctionDef)):
                pytest.fail("Passive interfaces cannot acquire or schedule work")
    for path in (root / "autonomy").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("landing_interfaces")
