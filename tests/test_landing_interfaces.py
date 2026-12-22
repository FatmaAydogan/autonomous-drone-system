"""Deterministic data-boundary tests; no sensing algorithm or hardware fixture."""

from dataclasses import FrozenInstanceError, replace
from typing import Any, cast

import pytest

from landing_interfaces.contracts import (
    DockReport,
    DockSource,
    InterfaceAvailability,
    LandingTargetReport,
    LandingTargetSource,
    dock_availability,
    landing_target_availability,
)
from perception.contracts import PerceptionResult, ProcessingMetadata
from sensors.contracts import (
    SensorError,
    SensorIdentity,
    SensorMeasurement,
    SensorObservation,
    SensorStatus,
)

IDENTITY = SensorIdentity("sample", "declared-scalar", "producer")
ERROR = SensorError("SYNTHETIC", "Synthetic unavailable data")


def observation(status: SensorStatus = SensorStatus.AVAILABLE) -> SensorObservation:
    return SensorObservation(
        IDENTITY,
        10 if status is SensorStatus.AVAILABLE else None,
        status,
        (SensorMeasurement("declared-value", 1, "declared-unit"),)
        if status is SensorStatus.AVAILABLE
        else (),
        measured_at=999,
        measurement_clock="unsynchronized-source",
        message_id="sample-1",
        error=ERROR if status in (SensorStatus.ERROR, SensorStatus.INVALID) else None,
    )


def target(status: SensorStatus = SensorStatus.AVAILABLE) -> LandingTargetReport:
    return LandingTargetReport(
        "target-1",
        "producer-frame",
        PerceptionResult(
            "result-1",
            status,
            ProcessingMetadata("producer-algorithm", 10, 11),
            (observation(),) if status is SensorStatus.AVAILABLE else (),
            (SensorMeasurement("declared-output", 2, "declared-unit"),)
            if status is SensorStatus.AVAILABLE
            else (),
            received_at=11,
            error=ERROR
            if status in (SensorStatus.ERROR, SensorStatus.INVALID)
            else None,
        ),
    )


def assess_target(
    report: LandingTargetReport | None, **changes: Any
) -> InterfaceAvailability:
    options: dict[str, Any] = {
        "expected_target_id": "target-1",
        "expected_frame_id": "producer-frame",
        "expected_processor_id": "producer-algorithm",
        "expected_sources": (IDENTITY,),
        "now": 12,
        "max_receipt_age": 2,
        "max_result_age": 1,
    }
    options.update(changes)
    return landing_target_availability(report, **options)


def assess_dock(report: DockReport | None, **changes: Any) -> InterfaceAvailability:
    options: dict[str, Any] = {
        "enabled": True,
        "expected_dock_id": "dock-1",
        "expected_identity": IDENTITY,
        "now": 12,
        "max_receipt_age": 2,
    }
    options.update(changes)
    return dock_availability(report, **options)


def test_reports_preserve_exact_objects_time_units_and_unverified_source_age() -> None:
    report = target()
    available = assess_target(report)
    assert available.available and available.report is report
    assert not available.source_age_verified
    source = report.result.provenance[0]
    assert source.received_at == 10 and source.measured_at == 999
    assert source.message_id == "sample-1"
    assert source.measurements[0].unit == "declared-unit"
    dock = DockReport("dock-1", source)
    assert assess_dock(dock).report is dock
    assert dock.observation is source


@pytest.mark.parametrize("kind", ["target", "dock"])
@pytest.mark.parametrize("bad", [None, True, 1, "", "  ", [], object()])
def test_report_identity_rejects_malformed_values(kind: str, bad: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        if kind == "target":
            replace(target(), target_id=bad)
        else:
            DockReport(bad, observation())


@pytest.mark.parametrize("bad", [None, True, 1, "", " ", []])
def test_reference_frame_is_explicit_nonempty_text(bad: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        replace(target(), frame_id=bad)


@pytest.mark.parametrize("bad", [None, True, "payload", object()])
def test_wrong_nested_report_types(bad: Any) -> None:
    with pytest.raises(TypeError):
        LandingTargetReport("target", "frame", bad)
    with pytest.raises(TypeError):
        DockReport("dock", bad)


@pytest.mark.parametrize(
    "field", ["expected_target_id", "expected_frame_id", "expected_processor_id"]
)
@pytest.mark.parametrize("bad", [None, "", " ", True, 3])
def test_expected_labels_are_required(field: str, bad: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        assess_target(None, **{field: bad})


@pytest.mark.parametrize(
    "field,reason",
    [("target_id", "TARGET_MISMATCH"), ("frame_id", "FRAME_MISMATCH")],
)
def test_target_label_mismatch_has_no_fallback(field: str, reason: str) -> None:
    changes: dict[str, Any] = {field: "unexpected"}
    assessment = assess_target(replace(target(), **changes))
    assert assessment.reason == reason and assessment.report is None


def test_processor_and_exact_source_set_are_required() -> None:
    assert (
        assess_target(target(), expected_processor_id="other").reason
        == "PROCESSOR_MISMATCH"
    )
    for field in ("sensor_id", "source_id", "sensor_type"):
        unexpected = replace(IDENTITY, **{field: "other"})
        assert (
            assess_target(target(), expected_sources=(unexpected,)).reason
            == "SOURCE_MISMATCH"
        )
    extra = SensorIdentity("extra", "declared", "second")
    assert (
        assess_target(target(), expected_sources=(IDENTITY, extra)).reason
        == "SOURCE_MISMATCH"
    )
    report = target()
    second = replace(observation(), identity=extra)
    report = replace(
        report, result=replace(report.result, provenance=(observation(), second))
    )
    assert assess_target(report, expected_sources=(extra, IDENTITY)).available
    assert assess_target(report).reason == "SOURCE_MISMATCH"


@pytest.mark.parametrize(
    "expected",
    [
        None,
        [],
        (),
        (None,),
        (IDENTITY, IDENTITY),
        (IDENTITY, replace(IDENTITY, sensor_type="other")),
    ],
)
def test_malformed_or_duplicate_expected_sources(expected: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        assess_target(None, expected_sources=expected)


@pytest.mark.parametrize("status", list(SensorStatus))
def test_nonavailable_reports_preserve_status_and_error_without_data(
    status: SensorStatus,
) -> None:
    target_assessment = assess_target(target(status))
    dock_assessment = assess_dock(DockReport("dock-1", observation(status)))
    for value in (target_assessment, dock_assessment):
        assert value.available == (status is SensorStatus.AVAILABLE)
        if status is not SensorStatus.AVAILABLE:
            assert value.reason == status.name and value.report is None
            assert value.error is (
                ERROR if status in (SensorStatus.ERROR, SensorStatus.INVALID) else None
            )


@pytest.mark.parametrize(
    "now,reason",
    [(10, "FUTURE_RESULT"), (11, None), (12, None), (12.001, "STALE_RESULT")],
)
def test_target_result_age_boundaries(now: float, reason: str | None) -> None:
    value = assess_target(target(), now=now)
    assert value.reason == reason and value.available == (reason is None)


def test_reprocessing_and_delivery_do_not_refresh_source_receipt() -> None:
    report = target()
    refreshed = replace(
        report.result,
        processing=ProcessingMetadata("producer-algorithm", 14, 15),
        received_at=15,
    )
    value = assess_target(replace(report, result=refreshed), now=15)
    assert value.reason == "SOURCE_STALE" and value.report is None
    future_delivery = replace(report.result, received_at=13)
    assert (
        assess_target(replace(report, result=future_delivery)).reason
        == "FUTURE_RECEIPT"
    )


@pytest.mark.parametrize(
    "now,reason", [(9.9, "FUTURE_RECEIPT"), (10, None), (12, None), (12.001, "STALE")]
)
def test_dock_receipt_age_boundaries(now: float, reason: str | None) -> None:
    value = assess_dock(DockReport("dock-1", observation()), now=now)
    assert value.reason == reason and value.available == (reason is None)


@pytest.mark.parametrize("kind", ["target", "dock"])
@pytest.mark.parametrize("field", ["now", "max_receipt_age"])
@pytest.mark.parametrize(
    "bad",
    [
        None,
        True,
        "1",
        -1,
        float("nan"),
        float("inf"),
        -float("inf"),
        10**1000,
        -(10**1000),
    ],
)
def test_invalid_clock_and_budget_rejected_even_for_missing_data(
    kind: str, field: str, bad: Any
) -> None:
    with pytest.raises((TypeError, ValueError)):
        if kind == "target":
            assess_target(None, **{field: bad})
        else:
            assess_dock(None, **{field: bad})


@pytest.mark.parametrize(
    "bad", [None, True, "1", 0, -1, float("nan"), float("inf"), 10**1000, -(10**1000)]
)
def test_invalid_result_budget(bad: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        assess_target(None, max_result_age=bad)


@pytest.mark.parametrize("kind", ["target", "dock"])
def test_zero_receipt_budget_rejected(kind: str) -> None:
    with pytest.raises(ValueError):
        if kind == "target":
            assess_target(None, max_receipt_age=0)
        else:
            assess_dock(None, max_receipt_age=0)


@pytest.mark.parametrize(
    "cancelled,shutdown,reason",
    [(True, False, "CANCELLED"), (False, True, "SHUTDOWN"), (True, True, "SHUTDOWN")],
)
def test_explicit_stop_flags_do_not_expose_current_data(
    cancelled: bool, shutdown: bool, reason: str
) -> None:
    for value in (
        assess_target(target(), cancelled=cancelled, shutdown=shutdown),
        assess_dock(
            DockReport("dock-1", observation()), cancelled=cancelled, shutdown=shutdown
        ),
    ):
        assert not value.available and value.report is None and value.reason == reason


@pytest.mark.parametrize("flag", ["cancelled", "shutdown"])
@pytest.mark.parametrize("bad", [0, 1, None, "false"])
def test_lifecycle_flags_must_be_boolean(flag: str, bad: Any) -> None:
    with pytest.raises(TypeError):
        assess_target(None, **{flag: bad})
    with pytest.raises(TypeError):
        assess_dock(None, **{flag: bad})


def test_optional_dock_has_no_implicit_dependency_or_activation() -> None:
    assert dock_availability(None, now=0, max_receipt_age=1).reason == "DOCK_DISABLED"
    assert (
        dock_availability(
            DockReport("dock-1", observation()), now=12, max_receipt_age=2
        ).reason
        == "DOCK_DISABLED"
    )
    assert assess_dock(None).reason == "MISSING_DOCK"
    assert assess_target(None).reason == "MISSING_TARGET"
    assert assess_target(target()).available


@pytest.mark.parametrize(
    "options",
    [
        {"enabled": 1},
        {"expected_dock_id": ""},
        {"expected_identity": "sensor"},
        {"expected_identity": None},
        {"expected_dock_id": None},
    ],
)
def test_dock_configuration_errors(options: dict[str, Any]) -> None:
    with pytest.raises((TypeError, ValueError)):
        assess_dock(None, **options)


def test_dock_mismatch_and_latest_error_do_not_reuse_previous_healthy_data() -> None:
    good = DockReport("dock-1", observation())
    assert assess_dock(good).available
    assert assess_dock(replace(good, dock_id="other")).reason == "DOCK_MISMATCH"
    assert (
        assess_dock(good, expected_identity=replace(IDENTITY, source_id="other")).reason
        == "SOURCE_MISMATCH"
    )
    failed = DockReport("dock-1", observation(SensorStatus.ERROR))
    assert assess_dock(failed).error is ERROR
    assert assess_dock(failed).report is None
    assert assess_target(target(SensorStatus.ERROR)).report is None


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"reason": ""},
        {"reason": "x", "error": "bad"},
        {"report": "bad"},
        {"report": target(), "reason": "x"},
        {"report": target(), "error": ERROR},
        {"report": target(SensorStatus.ERROR)},
        {"report": DockReport("dock-1", observation(SensorStatus.MISSING))},
    ],
)
def test_availability_consistency(options: dict[str, Any]) -> None:
    with pytest.raises((TypeError, ValueError)):
        InterfaceAvailability(**options)


def test_envelopes_and_availability_are_immutable() -> None:
    report = target()
    for value, field in (
        (report, "target_id"),
        (DockReport("dock-1", observation()), "dock_id"),
        (assess_target(report), "reason"),
    ):
        with pytest.raises(FrozenInstanceError):
            setattr(value, field, "changed")


def test_cached_protocols_are_structural_and_exceptions_propagate() -> None:
    class Cached:
        def latest_target(self) -> LandingTargetReport | None:
            return target()

        def latest_dock(self) -> DockReport | None:
            return None

    source: LandingTargetSource = Cached()
    dock_source: DockSource = Cached()
    assert assess_target(source.latest_target()).available
    assert assess_dock(dock_source.latest_dock()).reason == "MISSING_DOCK"

    class Failed:
        def latest_target(self) -> LandingTargetReport | None:
            raise ConnectionError("Synthetic producer failure")

        def latest_dock(self) -> DockReport | None:
            raise ConnectionError("Synthetic producer failure")

    broken: LandingTargetSource = Failed()
    broken_dock: DockSource = Failed()
    for read in (broken.latest_target, broken_dock.latest_dock):
        with pytest.raises(ConnectionError):
            read()


def test_wrong_report_type_is_not_accepted_even_when_stopped() -> None:
    with pytest.raises(TypeError):
        assess_target(cast(Any, DockReport("dock-1", observation())), shutdown=True)
    with pytest.raises(TypeError):
        assess_dock(cast(Any, target()), shutdown=True)
