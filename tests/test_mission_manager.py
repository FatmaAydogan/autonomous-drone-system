import pytest

from autonomy.mission_manager import MissionManager, MissionState


def test_initial_state_is_idle() -> None:
    manager = MissionManager()

    assert manager.state is MissionState.IDLE


def test_successful_mission_lifecycle() -> None:
    manager = MissionManager()

    manager.prepare()
    assert manager.state is MissionState.READY

    manager.start()
    assert manager.state is MissionState.RUNNING

    manager.complete()
    assert manager.state is MissionState.COMPLETED


def test_mission_cannot_start_without_preparation() -> None:
    manager = MissionManager()

    with pytest.raises(RuntimeError):
        manager.start()

    assert manager.state is MissionState.IDLE


def test_mission_cannot_complete_before_start() -> None:
    manager = MissionManager()
    manager.prepare()

    with pytest.raises(RuntimeError):
        manager.complete()

    assert manager.state is MissionState.READY


def test_mission_can_fail_while_running() -> None:
    manager = MissionManager()

    manager.prepare()
    manager.start()
    manager.fail("Simulated mission failure")

    assert manager.state is MissionState.FAILED


def test_failed_mission_cannot_be_completed() -> None:
    manager = MissionManager()

    manager.prepare()
    manager.start()
    manager.fail("Simulated mission failure")

    with pytest.raises(RuntimeError):
        manager.complete()

    assert manager.state is MissionState.FAILED


def test_completed_mission_cannot_restart() -> None:
    manager = MissionManager()

    manager.prepare()
    manager.start()
    manager.complete()

    with pytest.raises(RuntimeError):
        manager.start()

    assert manager.state is MissionState.COMPLETED

@pytest.mark.parametrize(
    "initial_state",
    [MissionState.READY, MissionState.RUNNING],
)
def test_mission_can_be_cancelled(
    initial_state: MissionState,
) -> None:
    manager = MissionManager()
    manager.prepare()

    if initial_state is MissionState.RUNNING:
        manager.start()

    manager.cancel()

    assert manager.state is MissionState.CANCELLED


@pytest.mark.parametrize(
    "initial_state",
    [
        MissionState.IDLE,
        MissionState.COMPLETED,
        MissionState.FAILED,
        MissionState.CANCELLED,
    ],
)
def test_mission_cannot_be_cancelled_from_invalid_state(
    initial_state: MissionState,
) -> None:
    manager = MissionManager()

    if initial_state is MissionState.COMPLETED:
        manager.prepare()
        manager.start()
        manager.complete()
    elif initial_state is MissionState.FAILED:
        manager.prepare()
        manager.fail("Simulated mission failure")
    elif initial_state is MissionState.CANCELLED:
        manager.prepare()
        manager.cancel()

    with pytest.raises(RuntimeError):
        manager.cancel()

    assert manager.state is initial_state

@pytest.mark.parametrize(
    "final_state",
    [
        MissionState.COMPLETED,
        MissionState.FAILED,
        MissionState.CANCELLED,
    ],
)
def test_terminal_mission_cannot_be_restarted(
    #Ensures missions in terminal states cannot be reused.
    final_state: MissionState,
) -> None:
    manager = MissionManager()
    manager.prepare()
    manager.start()

    if final_state is MissionState.COMPLETED:
        manager.complete()
    elif final_state is MissionState.FAILED:
        manager.fail("Simulated mission failure")
    else:
        manager.cancel()

    with pytest.raises(RuntimeError):
        manager.prepare()

    with pytest.raises(RuntimeError):
        manager.start()

    assert manager.state is final_state

@pytest.mark.parametrize(
    ("operation", "expected_state"),
    [
        ("start", MissionState.IDLE),
        ("complete", MissionState.IDLE),
        ("cancel", MissionState.IDLE),
        ("fail", MissionState.IDLE),
    ],
)
def test_invalid_operation_preserves_mission_state(
    operation: str,
    expected_state: MissionState,
) -> None:
    manager = MissionManager()

    with pytest.raises(RuntimeError):
        if operation == "fail":
            manager.fail("Simulated mission failure")
        else:
            getattr(manager, operation)()

    assert manager.state is expected_state

def test_failure_reason_is_recorded() -> None:
    manager = MissionManager()
    manager.prepare()
    manager.start()

    manager.fail("MAVLink connection lost")

    assert manager.state is MissionState.FAILED
    assert manager.failure_reason == "MAVLink connection lost"


@pytest.mark.parametrize(
    "reason",
    ["", "   ", None, 123],
)
def test_invalid_failure_reason_is_rejected(reason: object) -> None:
    manager = MissionManager()
    manager.prepare()

    with pytest.raises(ValueError):
        manager.fail(reason)  # type: ignore[arg-type]

    assert manager.state is MissionState.READY
    assert manager.failure_reason is None