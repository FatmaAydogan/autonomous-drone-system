"""Unsupported execution is rejected without touching a borrowed transport."""

import ast
import logging
from pathlib import Path
from unittest.mock import MagicMock, call, patch

import pytest

from autonomy.drone_controller import DroneController
from autonomy.flight_supervisor import FlightSupervisor
from autonomy.mission_coordinator import MissionCoordinator, MonitoringConfig
from autonomy.mission_manager import MissionManager, MissionState
from telemetry.ownership import TelemetryBusyError


@pytest.mark.parametrize("altitude", [0.1, 5.0, 100.0])
@pytest.mark.parametrize("entry", ["start_mission", "_start_mission"])
def test_every_entry_rejects_without_controller_or_state_calls(
    altitude: float, entry: str, caplog: pytest.LogCaptureFixture
) -> None:
    manager = MissionManager()
    manager.prepare()
    controller = MagicMock()
    coordinator = MissionCoordinator(manager, controller)
    before = coordinator.monitoring_status
    with (
        patch.object(manager, "start", wraps=manager.start) as start,
        patch.object(manager, "fail", wraps=manager.fail) as fail,
        caplog.at_level(logging.WARNING),
        pytest.raises(
            NotImplementedError, match="^Mission execution is not implemented yet\\.$"
        ),
    ):
        getattr(coordinator, entry)(altitude)
    assert controller.mock_calls == []
    start.assert_not_called()
    fail.assert_not_called()
    assert manager.state is MissionState.READY
    assert manager.failure_reason is None
    assert coordinator.monitoring_status == before
    assert coordinator.last_recovery is None
    assert not coordinator.recovery_in_progress
    assert not coordinator.cancellation_requested
    assert getattr(caplog.records[-1], "event", None) == "mission_execution_unsupported"


def test_real_controller_borrowed_owner_and_transport_remain_untouched() -> None:
    manager = MissionManager()
    manager.prepare()
    controller = DroneController()
    connection = MagicMock()
    controller.connection = connection
    supervisor = FlightSupervisor(controller, clock=lambda: 10)
    coordinator = MissionCoordinator(manager, controller, supervisor)
    with controller.telemetry_access.claim("external-reader"):
        for _ in range(2):
            with pytest.raises(NotImplementedError):
                coordinator.start_mission(5)
            # The existing owner must still exclude controller reads/commands.
            with pytest.raises(TelemetryBusyError):
                controller.is_armed()
        assert connection.mock_calls == []
        assert controller.connection is connection
    with controller.telemetry_access.claim("next-owner"):
        pass
    assert manager.state is MissionState.READY


def test_pending_incident_monitoring_and_operation_lock_are_preserved() -> None:
    manager = MissionManager()
    manager.prepare()
    source = MagicMock()
    source.observe_flight.side_effect = ConnectionError("synthetic missing telemetry")
    supervisor = FlightSupervisor(source, clock=lambda: 10)
    coordinator = MissionCoordinator(manager, source, supervisor)
    with patch("autonomy.mission_coordinator.time.monotonic", return_value=10):
        coordinator.start_monitoring(MonitoringConfig(1, 0.25, 0.25, 2))
        before = coordinator.monitoring_tick()
        assert before.intervention_pending
        source.reset_mock()
        for _ in range(2):
            with pytest.raises(NotImplementedError):
                coordinator.start_mission(5)
            assert coordinator.monitoring_status == before
        assert source.mock_calls == []
        # Successful local stop proves start's finally released its own lock.
        coordinator.stop_monitoring()
    assert manager.state is MissionState.READY
    assert manager.failure_reason is None
    assert coordinator.monitoring_status.intervention_pending


@pytest.mark.parametrize("operation", ["cancel_mission", "shutdown"])
def test_cancelled_or_closed_start_preserves_existing_contract(operation: str) -> None:
    manager = MissionManager()
    manager.prepare()
    source = MagicMock()
    coordinator = MissionCoordinator(manager, source)
    getattr(coordinator, operation)()
    before = coordinator.monitoring_status
    with pytest.raises(RuntimeError, match="closed|READY"):
        coordinator.start_mission(5)
    assert manager.state is MissionState.CANCELLED
    assert manager.failure_reason is None
    assert coordinator.cancellation_requested
    assert coordinator.monitoring_status == before
    assert source.mock_calls == []


@pytest.mark.parametrize(
    "state", [s for s in MissionState if s is not MissionState.READY]
)
def test_all_other_states_remain_unchanged(state: MissionState) -> None:
    manager = MissionManager()
    if state is not MissionState.IDLE:
        manager.prepare()
        if state is MissionState.FAILED:
            manager.fail("existing error")
        elif state is MissionState.CANCELLED:
            manager.cancel()
        else:
            manager.start()
            if state is MissionState.COMPLETED:
                manager.complete()
    controller = MagicMock()
    coordinator = MissionCoordinator(manager, controller)
    reason = manager.failure_reason
    with pytest.raises(RuntimeError, match="READY"):
        coordinator.start_mission(5)
    assert manager.state is state
    assert manager.failure_reason == reason
    assert controller.mock_calls == []


def test_busy_request_does_not_release_another_operation_lock() -> None:
    manager = MissionManager()
    manager.prepare()
    controller = MagicMock()
    coordinator = MissionCoordinator(manager, controller)
    with coordinator._operation_lock:
        with pytest.raises(RuntimeError, match="already in progress"):
            coordinator.start_mission(5)
        assert coordinator._operation_lock.locked()
    assert controller.mock_calls == []


def test_preparation_remains_supported_then_start_is_inert() -> None:
    manager = MissionManager()
    controller = MagicMock()
    controller.verify_sitl.return_value = True
    controller.check_preflight_state.return_value = True
    coordinator = MissionCoordinator(manager, controller)
    assert coordinator.prepare_mission() is MissionState.READY
    assert controller.mock_calls == [
        call.connect(),
        call.verify_sitl(),
        call.check_preflight_state(),
    ]
    controller.reset_mock()
    with pytest.raises(NotImplementedError):
        coordinator.start_mission(5)
    assert controller.mock_calls == []
    assert manager.state is MissionState.READY


def test_start_implementation_has_no_controller_or_recovery_path() -> None:
    path = Path(__file__).resolve().parents[1] / "autonomy/mission_coordinator.py"
    tree = ast.parse(path.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name in (
            "start_mission",
            "_start_mission",
        ):
            for child in ast.walk(node):
                if isinstance(child, ast.Attribute):
                    assert child.attr not in {
                        "_controller",
                        "_supervisor",
                        "_run_recovery",
                        "_recover_after_altitude_failure",
                        "_record_failure",
                        "_check_start_allowed",
                    }


@pytest.mark.parametrize("operation", ["cancel_mission", "shutdown"])
def test_stop_during_argument_validation_cannot_reach_startup(operation: str) -> None:
    manager = MissionManager()
    manager.prepare()
    controller = MagicMock()
    coordinator = MissionCoordinator(manager, controller)

    def stop_before_guard(value: object) -> bool:
        getattr(coordinator, operation)()
        return True

    with (
        patch(
            "autonomy.mission_coordinator.is_finite_number",
            side_effect=stop_before_guard,
        ),
        pytest.raises(RuntimeError, match="before ARM"),
    ):
        coordinator.start_mission(5)
    assert controller.mock_calls == []
    assert manager.state is MissionState.CANCELLED
    assert manager.failure_reason is None
    assert coordinator.cancellation_requested
