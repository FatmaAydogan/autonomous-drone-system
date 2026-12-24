"""Step 13 preparation: fake system snapshots, never live transport or flight."""

from collections.abc import Iterator
from dataclasses import dataclass
from unittest.mock import MagicMock, patch

import pytest

from autonomy.drone_controller import DroneController
from autonomy.execution_lifecycle import LifecycleEvent, review_lifecycle_event
from autonomy.flight_supervisor import FlightSupervisor
from autonomy.mission_coordinator import (
    MissionCancellationRequested,
    MissionCoordinator,
    MonitoringConfig,
)
from autonomy.mission_manager import MissionManager, MissionState
from integration.navigation_review import (
    ArrivalAssessment,
    ArrivalReviewRequirements,
    RouteSnapshot,
    capture_route,
    review_arrival,
)
from landing_interfaces.contracts import LandingTargetReport
from landing_interfaces.exchange import (
    ClockDomain,
    DeclaredTarget,
    MeasurementSpec,
    ObservationContract,
    ReferenceFrame,
    ResultContract,
    dock_data_availability,
    target_data_availability,
)
from navigation.route import Route
from navigation.waypoint import Waypoint
from perception.contracts import (
    PerceptionResult,
    ProcessingMetadata,
    perception_availability,
)
from sensors.adapters import position_snapshot_to_sensor
from sensors.contracts import SensorMeasurement, SensorStatus, sensor_availability
from telemetry.flight_observation import FlightObservation, PositionSnapshot
from telemetry.ownership import TelemetryBusyError, TelemetryOwnership


@dataclass
class FakeSystem:
    manager: MissionManager
    source: MagicMock
    coordinator: MissionCoordinator
    clock: list[float]
    ownership: TelemetryOwnership
    route: Route
    baseline: RouteSnapshot
    requirements: ArrivalReviewRequirements
    initial: PositionSnapshot


def observe(system: FakeSystem, timeout: float) -> FlightObservation:
    with system.ownership.claim("observer"):
        now = system.clock[0]
        return FlightObservation(
            now, "GUIDED", True, now, 5, position=PositionSnapshot(38, 29, 5, 1, 1, now)
        )


@pytest.fixture
def system() -> Iterator[FakeSystem]:
    manager = MissionManager()
    manager.prepare()
    source = MagicMock(spec=DroneController)
    source.connection = MagicMock()
    clock = [10.0]
    coordinator = MissionCoordinator(
        manager, source, FlightSupervisor(source, clock=lambda: clock[0])
    )
    targets = Route()
    targets.add_waypoint(Waypoint(38, 29, 5))
    config = ArrivalReviewRequirements(
        3,
        0.25,
        1,
        0.1,
        1,
        1,
        ClockDomain("receipt", "mock-session"),
        ReferenceFrame(
            "global-home", "mock-only-agreement", "mock-home", ("lat", "lon", "alt")
        ),
    )
    value = FakeSystem(
        manager,
        source,
        coordinator,
        clock,
        TelemetryOwnership(),
        targets,
        capture_route(targets),
        config,
        PositionSnapshot(38, 29, 5, 1, 1, 10),
    )
    source.observe_flight.side_effect = lambda timeout: observe(value, timeout)
    with patch(
        "autonomy.mission_coordinator.time.monotonic", side_effect=lambda: clock[0]
    ):
        coordinator.start_monitoring(MonitoringConfig(1, 0.25, 0.25, 2))
        coordinator.monitoring_tick()
        yield value
        coordinator.shutdown()


def arrival(system: FakeSystem, *, recovering: bool = False) -> ArrivalAssessment:
    return review_arrival(
        system.requirements,
        mission_state=system.manager.state,
        monitoring=system.coordinator.monitoring_status,
        route=system.route,
        expected_route=system.baseline,
        waypoint_index=0,
        now=system.clock[0],
        declared_clock=system.requirements.receipt_clock,
        declared_frame=system.requirements.frame,
        deadline=13,
        recovery_in_progress=recovering,
    )


def assess_data(system: FakeSystem) -> tuple[bool, bool, bool]:
    # Synthetic scalar output only; no camera algorithm or precision landing.
    sample = position_snapshot_to_sensor(system.initial, sensor_id="position")
    output = PerceptionResult(
        "synthetic-result",
        SensorStatus.AVAILABLE,
        ProcessingMetadata("mock-processor", system.clock[0], system.clock[0]),
        (sample,),
        (SensorMeasurement("synthetic-signal", 1, "declared-unit"),),
    )
    source_contract = ObservationContract(
        sample.identity,
        system.requirements.receipt_clock,
        tuple(MeasurementSpec(item.name, item.unit) for item in sample.measurements),
    )
    contract = ResultContract(
        system.requirements.frame,
        system.requirements.receipt_clock,
        (MeasurementSpec("synthetic-signal", "declared-unit"),),
        (source_contract,),
    )
    target = DeclaredTarget(
        LandingTargetReport("mock-target", contract.frame.frame_id, output), contract
    )
    status = system.coordinator.monitoring_status
    assessed = target_data_availability(
        target,
        expected=contract,
        now_clock=system.requirements.receipt_clock,
        expected_target_id="mock-target",
        expected_processor_id="mock-processor",
        now=system.clock[0],
        max_receipt_age=3,
        max_result_age=1,
        cancelled=status.cancellation_requested,
        shutdown=status.shutdown_requested,
    )
    return (
        sensor_availability(sample, now=system.clock[0], max_receipt_age=3).available,
        perception_availability(
            output, now=system.clock[0], max_receipt_age=3, max_result_age=1
        ).available,
        assessed.available,
    )


def test_all_passive_interfaces_preserve_transport_owner_and_start_guard(
    system: FakeSystem,
) -> None:
    before = system.coordinator.monitoring_status
    calls = list(system.source.mock_calls)
    with system.ownership.claim("external-owner"):
        result = arrival(system)
        assert result.available and result.proximity_met
        assert not result.arrival_confirmed and not result.execution_enabled
        assert assess_data(system) == (True, True, True)
        assert not dock_data_availability(
            None, now_clock=system.requirements.receipt_clock, now=10, max_receipt_age=1
        ).available
        for _ in range(2):
            with pytest.raises(NotImplementedError):
                system.coordinator.start_mission(5)
        with pytest.raises(TelemetryBusyError), system.ownership.claim("other-owner"):
            pass
    assert system.source.mock_calls == calls
    assert system.source.connection.mock_calls == []
    assert system.manager.state is MissionState.READY
    assert system.coordinator.monitoring_status == before


@pytest.mark.parametrize(
    "fault",
    [
        "connection",
        "ownership",
        "cancel",
        "shutdown",
        "stale",
        "prior-incident",
        "recovery-failure",
        "route-change",
        "deadline",
    ],
)
def test_data_availability_never_overrides_system_safety_context(
    system: FakeSystem, fault: str
) -> None:
    system.clock[0] = 11
    if fault in ("connection", "prior-incident"):
        system.source.observe_flight.side_effect = ConnectionError(
            "mock transport failure"
        )
        system.coordinator.monitoring_tick()
        if fault == "prior-incident":
            system.source.observe_flight.side_effect = lambda timeout: observe(
                system, timeout
            )
            system.clock[0] = 12
            system.coordinator.monitoring_tick()
    elif fault == "ownership":
        with system.ownership.claim("external-owner"):
            system.coordinator.monitoring_tick()
    elif fault == "cancel":
        system.coordinator.cancel_mission()
    elif fault == "shutdown":
        system.coordinator.shutdown()
        system.coordinator.shutdown()
    elif fault == "stale":
        system.clock[0] = 14
    elif fault == "recovery-failure":
        system.source.recover_landing.side_effect = ConnectionError(
            "mock recovery failure"
        )
        with pytest.raises(ConnectionError):
            system.coordinator._run_recovery()
    elif fault == "route-change":
        system.route.get_waypoints()[0].relative_altitude_m = 6
    else:
        system.clock[0] = 13
    before = system.coordinator.monitoring_status
    calls = list(system.source.mock_calls)
    with system.ownership.claim("external-owner"):
        value = arrival(system)
        assert not value.available and not value.arrival_confirmed
        assess_data(system)
        with pytest.raises(RuntimeError):
            system.coordinator.start_mission(5)
    assert system.source.mock_calls == calls
    assert system.source.connection.mock_calls == []
    assert system.coordinator.monitoring_status == before
    assert system.manager.state not in (MissionState.RUNNING, MissionState.COMPLETED)
    if fault == "prior-incident":
        assert before.receipt_current and before.intervention_pending
    if fault in (
        "connection",
        "ownership",
        "prior-incident",
        "recovery-failure",
        "stale",
    ):
        assert before.operator_intervention_required


def test_cancellation_keeps_monitoring_and_duplicate_cancel_is_non_destructive(
    system: FakeSystem,
) -> None:
    assert system.coordinator.cancel_mission() is MissionState.CANCELLED
    with pytest.raises(RuntimeError, match="READY or RUNNING"):
        system.coordinator.cancel_mission()
    system.clock[0] = 11
    system.coordinator.monitoring_tick()
    status = system.coordinator.monitoring_status
    assert status.enabled and status.receipt_current and status.cancellation_requested
    assert not arrival(system).available
    assert system.manager.failure_reason is None
    system.source.arm.assert_not_called()
    system.source.takeoff.assert_not_called()


def test_duplicate_stop_and_shutdown_do_not_clear_intervention_or_close_transport(
    system: FakeSystem,
) -> None:
    stopped = system.coordinator.stop_monitoring()
    assert system.coordinator.stop_monitoring() == stopped
    system.coordinator.shutdown()
    closed = system.coordinator.monitoring_status
    system.coordinator.shutdown()
    assert system.coordinator.monitoring_status == closed
    assert closed.intervention_pending and closed.shutdown_requested
    assert system.source.connection.mock_calls == []


@pytest.mark.parametrize("phase", ["connect", "verify_sitl", "check_preflight_state"])
def test_shutdown_during_each_preparation_phase_stops_later_calls(phase: str) -> None:
    manager = MissionManager()
    source = MagicMock()
    source.verify_sitl.return_value = True
    source.check_preflight_state.return_value = True
    coordinator = MissionCoordinator(manager, source)

    def stop() -> bool:
        coordinator.shutdown()
        return True

    getattr(source, phase).side_effect = stop
    with pytest.raises(MissionCancellationRequested):
        coordinator.prepare_mission()
    names = [item[0] for item in source.mock_calls]
    assert (
        names
        == ["connect", "verify_sitl", "check_preflight_state"][
            : ["connect", "verify_sitl", "check_preflight_state"].index(phase) + 1
        ]
    )
    assert manager.state is MissionState.CANCELLED and manager.failure_reason is None
    assert coordinator.cancellation_requested


def test_existing_recovery_cannot_be_reentered_or_advanced_by_passive_review(
    system: FakeSystem,
) -> None:
    def recovery() -> bool:
        with system.ownership.claim("controller"):
            assert system.coordinator.recovery_in_progress
            with pytest.raises(RuntimeError, match="already in progress"):
                system.coordinator._run_recovery()
            assert "RECOVERY_IN_PROGRESS" in arrival(system, recovering=True).blockers
            decision = review_lifecycle_event(
                LifecycleEvent.RECOVERY_HANDOFF,
                system.manager.state,
                recovery_in_progress=True,
                intervention_pending=False,
            )
            assert "RECOVERY_ALREADY_IN_PROGRESS" in decision.diagnostics
            assert not decision.transition_applied
            return True

    system.source.recover_landing.side_effect = recovery
    assert system.coordinator._run_recovery() is True
    system.source.recover_landing.assert_called_once_with()
    assert system.manager.state is MissionState.READY
    assert system.coordinator.last_recovery is not None
    assert system.coordinator.last_recovery.attempt == 1
@pytest.mark.parametrize(
    ("source_times", "expected_count", "expected_reason", "expected_met"),
    [
        (
            [1000, 1500, 2000, 2500, 3000, 3500, 4000],
            7,
            "LOCAL_PROXIMITY_SEQUENCE_MET",
            True,
        ),
        (
            [1000, 1000, 1000, 1000, 1000, 1000, 1000],
            0,
            "SOURCE_TIME_NOT_ADVANCING",
            False,
        ),
        (
            [2000, 1500],
            0,
            "SOURCE_TIME_REGRESSED",
            False,
        ),
    ],
)
def test_monitoring_to_source_time_sequence_remains_passive(
    system,
    source_times,
    expected_count,
    expected_reason,
    expected_met,
):
    from dataclasses import replace

    from integration.proximity_sequence import (
        ProximitySequence,
        ProximitySequencePolicy,
    )

    requirements = replace(
        system.requirements,
        max_receipt_age_s=1.0,
        horizontal_tolerance_m=2.0,
        altitude_tolerance_m=0.5,
    )
    sequence = ProximitySequence(
        requirements=requirements,
        policy=ProximitySequencePolicy(
            dwell_s=3.0,
            minimum_samples=7,
            maximum_gap_s=1.0,
        ),
        route=system.baseline,
        waypoint_index=0,
        deadline=20.0,
        require_source_time_progress=True,
    )

    timestamps = iter(source_times)

    def observe_with_source_time(timeout):
        observation = observe(system, timeout)
        assert observation.position is not None
        return replace(
            observation,
            position=replace(
                observation.position,
                time_boot_ms=next(timestamps),
            ),
        )

    system.source.observe_flight.side_effect = observe_with_source_time
    system.source.reset_mock()
    system.source.connection.reset_mock()

    for index in range(len(source_times)):
        # The fixture schedules monitoring at one-second intervals.
        system.clock[0] = 11.0 + index
        system.coordinator.monitoring_tick()

        evidence = sequence.update(
            mission_state=system.manager.state,
            monitoring=system.coordinator.monitoring_status,
            route=system.route,
            now=system.clock[0],
            declared_clock=requirements.receipt_clock,
            declared_frame=requirements.frame,
            recovery_in_progress=False,
        )

        if index < 6:
            assert not evidence.sequence_met

    assert evidence.sample_count == expected_count
    assert evidence.reason == expected_reason
    assert evidence.sequence_met is expected_met

    assert not evidence.arrival_confirmed
    assert not evidence.execution_enabled
    assert not evidence.source_age_verified
    assert system.manager.state is MissionState.READY
    assert capture_route(system.route) == system.baseline

    assert system.source.observe_flight.call_count == len(source_times)
    assert all(
        recorded_call[0] == "observe_flight"
        for recorded_call in system.source.mock_calls
    )
    assert system.source.connection.mock_calls == []