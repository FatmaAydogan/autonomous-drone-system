"""Deterministic safety regressions; these tests provide no flight evidence."""

from collections.abc import Iterator
from types import SimpleNamespace
from typing import cast
from unittest.mock import MagicMock, patch

import pytest
from pymavlink import mavutil

from autonomy.drone_controller import DroneController
from autonomy.mission_coordinator import MissionCoordinator
from autonomy.mission_manager import MissionManager, MissionState

Telemetry = tuple[DroneController, MagicMock, list[object]]


def _assert_start_rejected(
    manager: MissionManager, controller: MagicMock, coordinator: MissionCoordinator
) -> None:
    """Configured flight outcomes must remain unreachable for unsupported starts."""
    before_calls = list(controller.mock_calls)
    before_reason = manager.failure_reason
    before_recovery = coordinator.last_recovery
    before_status = coordinator.monitoring_status
    with pytest.raises(NotImplementedError, match="Mission execution is not implemented yet"):
        coordinator.start_mission(5.0)
    assert controller.mock_calls == before_calls
    assert manager.state is MissionState.READY
    assert manager.failure_reason == before_reason
    assert coordinator.last_recovery is before_recovery
    after_status = coordinator.monitoring_status
    assert after_status.enabled == before_status.enabled
    assert after_status.intervention_pending == before_status.intervention_pending
    assert after_status.pending_incidents == before_status.pending_incidents


def message(
    kind: str, system: int = 1, component: int = 1, **fields: object
) -> SimpleNamespace:
    return SimpleNamespace(
        get_type=lambda: kind,
        get_srcSystem=lambda: system,
        get_srcComponent=lambda: component,
        **fields,
    )


@pytest.fixture
def telemetry() -> Iterator[Telemetry]:
    controller = DroneController()
    connection = MagicMock()
    connection.target_system = 1
    connection.target_component = 1
    controller.connection = connection
    clock = [0.0]
    messages: list[object] = []

    def receive(**kwargs: object) -> object:
        clock[0] += min(0.25, cast(float, kwargs["timeout"]))
        return messages.pop(0) if messages else None

    connection.recv_match.side_effect = receive
    with patch(
        "autonomy.drone_controller.time.monotonic", side_effect=lambda: clock[0]
    ):
        yield controller, connection, messages


@pytest.mark.parametrize("method", ["check_preflight_state", "wait_until_landed"])
def test_ground_confirmation_requires_both_valid_states(
    telemetry: Telemetry, method: str
) -> None:
    controller, _, messages = telemetry
    messages.extend(
        [
            message("EXTENDED_SYS_STATE", landed_state=1),
            message("HEARTBEAT", base_mode=0),
        ]
    )
    assert getattr(controller, method)(timeout=1.0) is True


@pytest.mark.parametrize("method", ["check_preflight_state", "wait_until_landed"])
@pytest.mark.parametrize("system, component", [(2, 1), (1, 2)])
def test_ground_confirmation_rejects_foreign_telemetry(
    telemetry: Telemetry, method: str, system: int, component: int
) -> None:
    controller, _, messages = telemetry
    messages.extend(
        [
            message("EXTENDED_SYS_STATE", system, component, landed_state=1),
            message("HEARTBEAT", base_mode=0),
        ]
    )
    with pytest.raises(TimeoutError):
        getattr(controller, method)(timeout=1.0)


@pytest.mark.parametrize("method", ["check_preflight_state", "wait_until_landed"])
@pytest.mark.parametrize("invalid", [None, True, "0", -1, 256])
def test_invalid_heartbeat_invalidates_previous_ground_confirmation(
    telemetry: Telemetry, method: str, invalid: object
) -> None:
    controller, _, messages = telemetry
    messages.extend(
        [
            message("HEARTBEAT", base_mode=0),
            message("HEARTBEAT", base_mode=invalid),
            message("EXTENDED_SYS_STATE", landed_state=1),
        ]
    )
    with pytest.raises(TimeoutError):
        getattr(controller, method)(timeout=1.0)


@pytest.mark.parametrize("method", ["check_preflight_state", "wait_until_landed"])
@pytest.mark.parametrize("invalid", [None, True, "1", 0, 2, -1, 256])
def test_invalid_ground_state_invalidates_previous_confirmation(
    telemetry: Telemetry, method: str, invalid: object
) -> None:
    controller, _, messages = telemetry
    messages.extend(
        [
            message("EXTENDED_SYS_STATE", landed_state=1),
            message("EXTENDED_SYS_STATE", landed_state=invalid),
            message("HEARTBEAT", base_mode=0),
        ]
    )
    with pytest.raises(TimeoutError):
        getattr(controller, method)(timeout=1.0)


@pytest.mark.parametrize("method", ["check_preflight_state", "wait_until_landed"])
def test_ground_confirmation_honors_configured_freshness(
    telemetry: Telemetry, method: str
) -> None:
    controller, _, messages = telemetry
    controller.telemetry_freshness = 0.1
    messages.extend(
        [
            message("EXTENDED_SYS_STATE", landed_state=1),
            message("HEARTBEAT", base_mode=0),
        ]
    )
    with pytest.raises(TimeoutError):
        getattr(controller, method)(timeout=1.0)


@pytest.mark.parametrize("method", ["check_preflight_state", "wait_until_landed"])
def test_ground_confirmation_rejects_unexpected_messages(
    telemetry: Telemetry, method: str
) -> None:
    controller, _, messages = telemetry
    messages.extend(
        [
            message("STATUSTEXT", landed_state=1, base_mode=0),
            message("HEARTBEAT", base_mode=0),
        ]
    )
    with pytest.raises(TimeoutError):
        getattr(controller, method)(timeout=1.0)


@pytest.mark.parametrize("mode", ["LAND", "RTL", "SMART_RTL"])
def test_recovery_preserves_existing_autonomous_recovery(mode: str) -> None:
    controller = DroneController()
    controller.connection = MagicMock()
    with (
        patch.object(controller, "is_armed", return_value=True),
        patch.object(controller, "get_flight_mode", return_value=mode),
        patch.object(controller, "land") as land,
        patch.object(controller, "wait_until_landed", return_value=True) as wait,
    ):
        assert controller.recover_landing() is True
    land.assert_not_called()
    wait.assert_called_once_with(timeout=60.0)


@pytest.mark.parametrize("unknown", [None, 0, 1, "ARMED"])
def test_recovery_rejects_unknown_arm_state(unknown: object) -> None:
    controller = DroneController()
    controller.connection = MagicMock()
    with (
        patch.object(controller, "is_armed", return_value=unknown),
        patch.object(controller, "land") as land,
        patch.object(controller, "wait_until_landed") as wait,
        pytest.raises(RuntimeError, match="ARM state is unknown"),
    ):
        controller.recover_landing()
    land.assert_not_called()
    wait.assert_not_called()


def test_recovery_rejects_unconfirmed_land_request() -> None:
    controller = DroneController()
    controller.connection = MagicMock()
    with (
        patch.object(controller, "is_armed", return_value=True),
        patch.object(controller, "get_flight_mode", return_value="GUIDED"),
        patch.object(controller, "land", return_value=False),
        patch.object(controller, "wait_until_landed") as wait,
        pytest.raises(RuntimeError, match="LAND mode verification failed"),
    ):
        controller.recover_landing()
    wait.assert_not_called()


@pytest.mark.parametrize("method", ["takeoff", "wait_until_altitude"])
@pytest.mark.parametrize(
    "invalid", [None, "5", True, False, 0, -1, float("nan"), float("inf")]
)
def test_controller_rejects_invalid_altitude_before_io(
    method: str, invalid: object
) -> None:
    controller = DroneController()
    connection = MagicMock()
    controller.connection = connection
    with pytest.raises(ValueError, match="altitude must be a finite positive number"):
        getattr(controller, method)(invalid)
    connection.mav.command_long_send.assert_not_called()
    connection.recv_match.assert_not_called()


@pytest.mark.parametrize(
    "method",
    [
        "verify_sitl",
        "check_preflight_state",
        "is_armed",
        "arm",
        "disarm",
        "wait_until_landed",
        "recover_landing",
    ],
)
@pytest.mark.parametrize(
    "invalid", [None, "5", True, False, 0, -1, float("nan"), float("inf")]
)
def test_invalid_timeout_has_no_io(method: str, invalid: object) -> None:
    controller = DroneController()
    connection = MagicMock()
    controller.connection = connection
    with pytest.raises(ValueError, match="Timeout"):
        getattr(controller, method)(timeout=invalid)
    connection.mav.command_long_send.assert_not_called()
    connection.recv_match.assert_not_called()


@pytest.mark.parametrize("method", ["arm", "disarm"])
@pytest.mark.parametrize("invalid", [None, True, "0", -1, 256])
def test_arm_commands_reject_malformed_heartbeat(
    telemetry: Telemetry, method: str, invalid: object
) -> None:
    controller, _, messages = telemetry
    messages.append(message("HEARTBEAT", base_mode=invalid))
    with pytest.raises(ValueError, match="Invalid HEARTBEAT base_mode"):
        getattr(controller, method)(timeout=1.0)


@pytest.mark.parametrize("method", ["arm", "disarm"])
def test_arm_acknowledgment_does_not_prove_state(
    telemetry: Telemetry, method: str
) -> None:
    controller, _, messages = telemetry
    messages.append(
        message(
            "COMMAND_ACK",
            command=mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM,
            result=mavutil.mavlink.MAV_RESULT_ACCEPTED,
        )
    )
    with pytest.raises(TimeoutError):
        getattr(controller, method)(timeout=1.0)


@pytest.mark.parametrize(
    "field, invalid",
    [
        ("base_mode", True),
        ("base_mode", None),
        ("custom_mode", None),
        ("custom_mode", -1),
    ],
)
def test_get_mode_rejects_malformed_fields(
    telemetry: Telemetry, field: str, invalid: object
) -> None:
    controller, _, messages = telemetry
    heartbeat = message("HEARTBEAT", base_mode=1, custom_mode=4)
    setattr(heartbeat, field, invalid)
    messages.append(heartbeat)
    with pytest.raises(ValueError, match="Invalid HEARTBEAT flight mode fields"):
        controller.get_flight_mode(timeout=1.0)


@pytest.mark.parametrize("mode", [None, "", "Mode(999)"])
def test_get_mode_rejects_unknown_mode(telemetry: Telemetry, mode: object) -> None:
    controller, _, messages = telemetry
    messages.append(message("HEARTBEAT", base_mode=1, custom_mode=999))
    with (
        patch("autonomy.drone_controller.mavutil.mode_string_v10", return_value=mode),
        pytest.raises(ValueError, match="Unknown HEARTBEAT flight mode"),
    ):
        controller.get_flight_mode(timeout=1.0)


@pytest.mark.parametrize("armed", [True, False, None])
@pytest.mark.parametrize("error_type", [RuntimeError, TimeoutError, ConnectionError])
def test_unsupported_start_preempts_takeoff_exception_records_arm_state_without_masking_error(
    armed: bool | None, error_type: type[Exception]
) -> None:
    manager = MissionManager()
    manager.prepare()
    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    error = error_type("TAKEOFF failed")
    controller.takeoff.side_effect = error
    controller.is_armed.return_value = armed
    coordinator = MissionCoordinator(manager, controller)
    _assert_start_rejected(manager, controller, coordinator)


def test_unsupported_start_preempts_altitude_and_recovery_errors_both_survive_in_diagnostics() -> None:
    manager = MissionManager()
    manager.prepare()
    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = True
    controller.wait_until_altitude.side_effect = ValueError(
        "Malformed altitude payload"
    )
    recovery_error = ConnectionError("Recovery transport unavailable")
    controller.recover_landing.side_effect = recovery_error
    coordinator = MissionCoordinator(manager, controller)
    _assert_start_rejected(manager, controller, coordinator)


@pytest.mark.parametrize(
    "method",
    ["get_flight_mode", "wait_until_landed", "check_preflight_state", "is_armed"],
)
def test_connection_errors_are_not_success(method: str) -> None:
    controller = DroneController()
    controller.connection = MagicMock()
    controller.connection.recv_match.side_effect = ConnectionError(
        "Transport unavailable"
    )
    with pytest.raises(ConnectionError, match="Transport unavailable"):
        getattr(controller, method)(timeout=1.0)


@pytest.mark.parametrize(
    "terminal", [MissionState.COMPLETED, MissionState.FAILED, MissionState.CANCELLED]
)
@pytest.mark.parametrize(
    "operation", ["prepare", "start", "complete", "fail", "cancel"]
)
def test_terminal_states_reject_every_operation(
    terminal: MissionState, operation: str
) -> None:
    manager = MissionManager()
    manager.prepare()
    manager.start()
    if terminal is MissionState.COMPLETED:
        manager.complete()
    elif terminal is MissionState.FAILED:
        manager.fail("Original failure")
    else:
        manager.cancel()
    original_reason = manager.failure_reason
    with pytest.raises(RuntimeError):
        if operation == "fail":
            manager.fail("Replacement failure")
        else:
            getattr(manager, operation)()
    assert manager.state is terminal
    assert manager.failure_reason == original_reason


@pytest.mark.parametrize("system, component", [(2, 1), (1, 2)])
def test_takeoff_ignores_acknowledgments_from_other_sources(
    telemetry: Telemetry, system: int, component: int
) -> None:
    controller, _, messages = telemetry
    messages.append(
        message(
            "COMMAND_ACK",
            system,
            component,
            command=mavutil.mavlink.MAV_CMD_NAV_TAKEOFF,
            result=mavutil.mavlink.MAV_RESULT_ACCEPTED,
        )
    )
    with pytest.raises(TimeoutError, match="acknowledgment not received"):
        controller.takeoff(10.0, timeout=1.0)


@pytest.mark.parametrize("invalid", [None, False, True, "0", -1, 256])
def test_takeoff_rejects_malformed_acknowledgment(
    telemetry: Telemetry, invalid: object
) -> None:
    controller, _, messages = telemetry
    messages.append(
        message(
            "COMMAND_ACK",
            command=mavutil.mavlink.MAV_CMD_NAV_TAKEOFF,
            result=invalid,
        )
    )
    with pytest.raises(ValueError, match="Invalid TAKEOFF acknowledgment result"):
        controller.takeoff(10.0, timeout=1.0)


def test_takeoff_accepted_ack_only_confirms_command(telemetry: Telemetry) -> None:
    controller, connection, messages = telemetry
    messages.append(
        message(
            "COMMAND_ACK",
            command=mavutil.mavlink.MAV_CMD_NAV_TAKEOFF,
            result=mavutil.mavlink.MAV_RESULT_ACCEPTED,
        )
    )
    assert controller.takeoff(10.0, timeout=1.0) is True
    # A separate altitude observation is mandatory, and none has arrived.
    with pytest.raises(TimeoutError):
        controller.wait_until_altitude(10.0, timeout=1.0)
    connection.mav.command_long_send.assert_called_once()


@pytest.mark.parametrize("mode", ["GUIDED", "LAND", "RTL"])
def test_get_flight_mode_returns_valid_decoded_mode(
    telemetry: Telemetry, mode: str
) -> None:
    controller, _, messages = telemetry
    messages.append(message("HEARTBEAT", base_mode=1, custom_mode=4))
    with patch("autonomy.drone_controller.mavutil.mode_string_v10", return_value=mode):
        assert controller.get_flight_mode(timeout=1.0) == mode


def test_altitude_requires_target_threshold(telemetry: Telemetry) -> None:
    controller, _, messages = telemetry
    messages.extend(
        [
            message("GLOBAL_POSITION_INT", relative_alt=9_000),
            message("GLOBAL_POSITION_INT", relative_alt=9_500),
        ]
    )
    assert controller.wait_until_altitude(10.0, timeout=1.0) is True


@pytest.mark.parametrize("mode", ["LAND", "RTL", "SMART_RTL", None])
def test_unsupported_start_preempts_post_takeoff_mode_change_never_reissues_guided(mode: object) -> None:
    manager = MissionManager()
    manager.prepare()
    controller = MagicMock()
    controller.set_flight_mode.return_value = True
    controller.arm.return_value = True
    controller.takeoff.return_value = True
    controller.wait_until_altitude.return_value = True
    controller.get_flight_mode.return_value = mode
    coordinator = MissionCoordinator(manager, controller)
    _assert_start_rejected(manager, controller, coordinator)


@pytest.mark.parametrize(
    "method",
    [
        "get_flight_mode",
        "wait_until_landed",
        "check_preflight_state",
        "wait_until_altitude",
        "is_armed",
        "set_flight_mode",
        "arm",
        "disarm",
        "takeoff",
        "verify_sitl",
    ],
)
def test_late_telemetry_does_not_confirm_state(method: str) -> None:
    controller = DroneController()
    connection = MagicMock()
    connection.target_system = 1
    connection.target_component = 1
    controller.connection = connection
    clock = [0.0]
    connection.mode_mapping.return_value = {"GUIDED": 4}
    payload = message(
        "HEARTBEAT", base_mode=129, custom_mode=4,
        autopilot=mavutil.mavlink.MAV_AUTOPILOT_ARDUPILOTMEGA,
        type=mavutil.mavlink.MAV_TYPE_QUADROTOR,
    )
    if method == "disarm":
        payload.base_mode = 1
    elif method == "wait_until_altitude":
        payload = message("GLOBAL_POSITION_INT", relative_alt=10_000)
    elif method == "takeoff":
        payload = message("COMMAND_ACK", command=22, result=0)
    elif method == "verify_sitl":
        payload = message("SIMSTATE")
    elif method in ("check_preflight_state", "wait_until_landed"):
        payload.base_mode = 1

    def receive(**kwargs: object) -> SimpleNamespace:
        if method in ("check_preflight_state", "wait_until_landed") and clock[0] == 0.0:
            clock[0] = 0.25
            return message("EXTENDED_SYS_STATE", landed_state=1)
        clock[0] = 2.0
        return payload

    connection.recv_match.side_effect = receive
    with (
        patch("autonomy.drone_controller.time.monotonic", side_effect=lambda: clock[0]),
        pytest.raises((TimeoutError, RuntimeError)),
    ):
        if method in ("wait_until_altitude", "takeoff"):
            getattr(controller, method)(10.0, timeout=1.0)
        elif method == "set_flight_mode":
            controller.set_flight_mode("GUIDED", timeout=1.0)
        else:
            getattr(controller, method)(timeout=1.0)


@pytest.mark.parametrize("invalid", [None, True, 0, -1, float("nan"), float("inf")])
def test_invalid_freshness_configuration_is_rejected(invalid: object) -> None:
    with pytest.raises(ValueError, match="Telemetry freshness"):
        DroneController(telemetry_freshness=cast(float, invalid))


@pytest.mark.parametrize(
    "invalid",
    [True, 10_000.0, "10000", float("nan"), float("inf"), 2**31, -(2**31) - 1],
)
def test_altitude_rejects_values_outside_mavlink_field_type(
    telemetry: Telemetry, invalid: object
) -> None:
    controller, _, messages = telemetry
    messages.append(message("GLOBAL_POSITION_INT", relative_alt=invalid))
    with pytest.raises(TimeoutError):
        controller.wait_until_altitude(10.0, timeout=1.0)


def test_connect_does_not_accept_missing_heartbeat() -> None:
    controller = DroneController()
    connection = MagicMock(spec=mavutil.mavfile)
    connection.wait_heartbeat.return_value = None
    with (
        patch(
            "autonomy.drone_controller.mavutil.mavlink_connection",
            return_value=connection,
        ),
        pytest.raises(TimeoutError, match="No heartbeat received"),
    ):
        controller.connect()
    assert controller.connection is None


def test_connect_records_heartbeat_source() -> None:
    controller = DroneController()
    connection = MagicMock(spec=mavutil.mavfile)
    connection.wait_heartbeat.return_value = message("HEARTBEAT", system=2, component=3)
    with patch(
        "autonomy.drone_controller.mavutil.mavlink_connection", return_value=connection
    ):
        controller.connect()
    assert controller.connection is connection
    assert connection.target_system == 2
    assert connection.target_component == 3


def test_sitl_verification_rejects_non_sitl_address() -> None:
    controller = DroneController(connection_string="udpin:127.0.0.1:14552")
    controller.connection = MagicMock()
    with pytest.raises(RuntimeError, match="Unexpected connection address"):
        controller.verify_sitl()
    controller.connection.recv_match.assert_not_called()


def test_sitl_verification_rejects_foreign_component(telemetry: Telemetry) -> None:
    controller, _, messages = telemetry
    messages.append(message("SIMSTATE", component=2))
    with pytest.raises(RuntimeError, match="SITL could not be verified"):
        controller.verify_sitl(timeout=1.0)
