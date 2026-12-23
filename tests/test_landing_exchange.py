"""Synthetic metadata compatibility tests without hardware or sensing semantics."""

from dataclasses import FrozenInstanceError, replace
from typing import Any, cast

import pytest

from landing_interfaces.contracts import (
    DockReport,
    LandingTargetReport,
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
from perception.contracts import PerceptionResult, ProcessingMetadata
from sensors.contracts import (
    SensorError,
    SensorIdentity,
    SensorMeasurement,
    SensorObservation,
    SensorStatus,
)

CLOCK = ClockDomain("synthetic-local", "session-1")
SOURCE_CLOCK = ClockDomain("synthetic-source", "source-session-1")
FRAME = ReferenceFrame(
    "synthetic-frame", "synthetic-definition-v1", "synthetic-origin", ("declared-axis",)
)
IDENTITY = SensorIdentity("synthetic-sensor", "scalar", "synthetic-producer")
INPUT = (MeasurementSpec("synthetic-input", "declared-input-unit"),)
OUTPUT = (MeasurementSpec("synthetic-output", "declared-output-unit"),)
SOURCE = ObservationContract(IDENTITY, CLOCK, INPUT, SOURCE_CLOCK)
SCHEMA = ResultContract(FRAME, CLOCK, OUTPUT, (SOURCE,))
ERROR = SensorError("SYNTHETIC", "Synthetic producer unavailable")


def observation(status: SensorStatus = SensorStatus.AVAILABLE) -> SensorObservation:
    return SensorObservation(
        IDENTITY,
        10 if status is SensorStatus.AVAILABLE else None,
        status,
        (SensorMeasurement("synthetic-input", 2, "declared-input-unit"),)
        if status is SensorStatus.AVAILABLE
        else (),
        measured_at=99999 if status is SensorStatus.AVAILABLE else None,
        measurement_clock=SOURCE_CLOCK.domain_id
        if status is SensorStatus.AVAILABLE
        else None,
        message_id="synthetic-message",
        error=ERROR if status in (SensorStatus.INVALID, SensorStatus.ERROR) else None,
    )


def target(status: SensorStatus = SensorStatus.AVAILABLE) -> DeclaredTarget:
    result = PerceptionResult(
        "synthetic-result",
        status,
        ProcessingMetadata("synthetic-processor", 10, 11),
        (observation(),) if status is SensorStatus.AVAILABLE else (),
        (SensorMeasurement("synthetic-output", 3, "declared-output-unit"),)
        if status is SensorStatus.AVAILABLE
        else (),
        received_at=11,
        error=ERROR if status in (SensorStatus.ERROR, SensorStatus.INVALID) else None,
    )
    return DeclaredTarget(
        LandingTargetReport("synthetic-target", FRAME.frame_id, result), SCHEMA
    )


def dock(status: SensorStatus = SensorStatus.AVAILABLE) -> DeclaredDock:
    return DeclaredDock(DockReport("synthetic-dock", observation(status)), SOURCE)


def assess(value: DeclaredTarget | None, **updates: Any) -> Any:
    options: dict[str, Any] = {
        "expected": SCHEMA,
        "now_clock": CLOCK,
        "expected_target_id": "synthetic-target",
        "expected_processor_id": "synthetic-processor",
        "now": 12,
        "max_receipt_age": 2,
        "max_result_age": 1,
    }
    options.update(updates)
    return target_data_availability(value, **options)


def assess_dock(value: DeclaredDock | None, **updates: Any) -> Any:
    options: dict[str, Any] = {
        "enabled": True,
        "expected": SOURCE,
        "expected_dock_id": "synthetic-dock",
        "now_clock": CLOCK,
        "now": 12,
        "max_receipt_age": 2,
    }
    options.update(updates)
    return dock_data_availability(value, **options)


def with_result(value: DeclaredTarget, **changes: Any) -> DeclaredTarget:
    return replace(
        value,
        report=replace(value.report, result=replace(value.report.result, **changes)),
    )


def test_strict_adapters_preserve_exact_report_identity_units_and_source_timestamps() -> (
    None
):
    value = target()
    result = assess(value)
    assert result.report is value.report and result.available
    source = value.report.result.provenance[0]
    assert source.measured_at == 99999 and source.received_at == 10
    assert source.measurement_clock == SOURCE_CLOCK.domain_id
    assert not result.source_age_verified
    dock_value = dock()
    assert assess_dock(dock_value).report is dock_value.report
    assert assess_dock(dock_value).report.observation is dock_value.report.observation


@pytest.mark.parametrize("field", ["domain_id", "epoch_id", "unit"])
@pytest.mark.parametrize("bad", [None, "", " ", 1, True])
def test_invalid_clock_metadata(field: str, bad: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        replace(CLOCK, **{field: bad})


@pytest.mark.parametrize("unit", ["ms", "seconds", "S"])
def test_timestamp_units_are_seconds_without_conversion(unit: str) -> None:
    with pytest.raises(ValueError):
        replace(CLOCK, unit=unit)


@pytest.mark.parametrize("field", ["frame_id", "definition_id", "origin_id"])
@pytest.mark.parametrize("bad", [None, "", " ", True, 1])
def test_invalid_frame_metadata(field: str, bad: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        replace(FRAME, **{field: bad})


@pytest.mark.parametrize("axes", [None, [], (), ("",), ("axis", "axis"), (1,)])
def test_frame_axes_must_be_explicit_immutable_and_unique(axes: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        replace(FRAME, axes=axes)


@pytest.mark.parametrize("field", ["name", "unit"])
@pytest.mark.parametrize("bad", [None, "", " ", 1])
def test_measurement_spec_requires_explicit_name_and_unit(field: str, bad: Any) -> None:
    with pytest.raises((TypeError, ValueError)):
        replace(INPUT[0], **{field: bad})


@pytest.mark.parametrize("measurements", [None, [], (), (None,), (INPUT[0], INPUT[0])])
def test_schema_payload_must_be_immutable_nonempty_and_unique(
    measurements: Any,
) -> None:
    with pytest.raises((TypeError, ValueError)):
        replace(SOURCE, measurements=measurements)
    with pytest.raises((TypeError, ValueError)):
        replace(SCHEMA, measurements=measurements)


@pytest.mark.parametrize(
    "changes",
    [
        {"identity": None},
        {"receipt_clock": "clock"},
        {"frame": "frame"},
        {"measurement_clock": "clock"},
    ],
)
def test_source_contract_nested_types(changes: dict[str, Any]) -> None:
    with pytest.raises(TypeError):
        replace(SOURCE, **changes)


@pytest.mark.parametrize(
    "changes",
    [{"frame": None}, {"receipt_clock": None}, {"sources": []}, {"sources": (None,)}],
)
def test_result_contract_nested_types(changes: dict[str, Any]) -> None:
    with pytest.raises(TypeError):
        replace(SCHEMA, **changes)


@pytest.mark.parametrize(
    "sources",
    [
        (),
        (SOURCE, SOURCE),
        (SOURCE, replace(SOURCE, identity=replace(IDENTITY, sensor_type="other"))),
    ],
)
def test_result_contract_duplicate_source_keys_rejected(
    sources: tuple[ObservationContract, ...],
) -> None:
    with pytest.raises(ValueError):
        replace(SCHEMA, sources=sources)


def test_mixed_local_input_processing_clocks_rejected_at_declaration() -> None:
    with pytest.raises(ValueError):
        replace(
            SCHEMA,
            sources=(replace(SOURCE, receipt_clock=replace(CLOCK, epoch_id="other")),),
        )


@pytest.mark.parametrize("field,value", [("report", None), ("contract", None)])
def test_typed_declarations_reject_bad_nested_data(field: str, value: Any) -> None:
    with pytest.raises(TypeError):
        replace(target(), **{field: value})
    with pytest.raises(TypeError):
        replace(dock(), **{field: value})


def test_target_report_cannot_contradict_its_declared_frame_label() -> None:
    value = target()
    with pytest.raises(ValueError):
        replace(value, report=replace(value.report, frame_id="another-frame"))


@pytest.mark.parametrize(
    "field,value",
    [("definition_id", "v2"), ("origin_id", "other"), ("axes", ("different-axis",))],
)
def test_matching_frame_label_is_insufficient_when_definition_origin_or_axes_differ(
    field: str, value: Any
) -> None:
    expected_frame = replace(FRAME, **{field: value})
    assert (
        assess(target(), expected=replace(SCHEMA, frame=expected_frame)).reason
        == "FRAME_MISMATCH"
    )


@pytest.mark.parametrize("field", ["domain_id", "epoch_id"])
def test_clock_mismatch_precedes_all_timestamp_arithmetic(field: str) -> None:
    different = replace(CLOCK, **{field: "other"})
    assert (
        assess(target(), now_clock=different, now=0).reason == "RECEIPT_CLOCK_MISMATCH"
    )
    assert (
        assess_dock(dock(), now_clock=different, now=0).reason
        == "RECEIPT_CLOCK_MISMATCH"
    )
    changed_source = replace(SOURCE, receipt_clock=different)
    declared = replace(
        target(),
        contract=replace(SCHEMA, receipt_clock=different, sources=(changed_source,)),
    )
    assert assess(declared, now=0).reason == "RECEIPT_CLOCK_MISMATCH"


def test_output_and_input_units_rejected_without_conversion_or_aliases() -> None:
    value = target()
    wrong_output = (SensorMeasurement("synthetic-output", 3, "different-unit"),)
    value = with_result(value, measurements=wrong_output)
    # Regression evidence: the old label-only API cannot assess unspecified units.
    assert landing_target_availability(
        value.report,
        expected_target_id="synthetic-target",
        expected_frame_id=FRAME.frame_id,
        expected_processor_id="synthetic-processor",
        expected_sources=(IDENTITY,),
        now=12,
        max_receipt_age=2,
        max_result_age=1,
    ).available
    assert assess(value).reason == "UNIT_MISMATCH"
    source = replace(
        observation(),
        measurements=(SensorMeasurement("synthetic-input", 2, "other-unit"),),
    )
    assert (
        assess(with_result(target(), provenance=(source,))).reason
        == "SOURCE_UNIT_MISMATCH"
    )
    assert (
        assess_dock(replace(dock(), report=DockReport("synthetic-dock", source))).reason
        == "UNIT_MISMATCH"
    )
    assert (
        assess(
            target(),
            expected=replace(
                SCHEMA,
                measurements=(MeasurementSpec("synthetic-output", "alias-unit"),),
            ),
        ).reason
        == "UNIT_MISMATCH"
    )


def test_missing_extra_or_renamed_measurements_are_not_silently_dropped() -> None:
    value = target()
    for measurements in (
        (SensorMeasurement("renamed", 1, "declared-output-unit"),),
        value.report.result.measurements + (SensorMeasurement("extra", 1, "u"),),
    ):
        result = assess(with_result(value, measurements=measurements))
        assert result.reason == "MEASUREMENT_SCHEMA_MISMATCH" and result.report is None


def test_schema_and_payload_order_do_not_imply_source_or_measurement_priority() -> None:
    extra = MeasurementSpec("second", "unit-2")
    second_source = replace(SOURCE, identity=replace(IDENTITY, sensor_id="second"))
    producer = replace(
        SCHEMA, measurements=OUTPUT + (extra,), sources=(SOURCE, second_source)
    )
    consumer = replace(
        SCHEMA, measurements=(extra,) + OUTPUT, sources=(second_source, SOURCE)
    )
    value = with_result(
        target(),
        measurements=(SensorMeasurement("second", 1, "unit-2"),)
        + target().report.result.measurements,
        provenance=(
            replace(observation(), identity=second_source.identity),
            observation(),
        ),
    )
    assert assess(replace(value, contract=producer), expected=consumer).available


@pytest.mark.parametrize("field", ["sensor_id", "source_id", "sensor_type"])
def test_unexpected_actual_source_identity_is_rejected(field: str) -> None:
    identity = replace(IDENTITY, **{field: "other"})
    value = with_result(
        target(), provenance=(replace(observation(), identity=identity),)
    )
    assert assess(value).reason == "SOURCE_MISMATCH"
    assert (
        assess_dock(
            replace(
                dock(),
                report=DockReport(
                    "synthetic-dock", replace(observation(), identity=identity)
                ),
            )
        ).reason
        == "SOURCE_MISMATCH"
    )


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"measurement_clock": None}, "SOURCE_MEASUREMENT_CLOCK_MISMATCH"),
        (
            {"measurement_clock": replace(SOURCE_CLOCK, epoch_id="reset")},
            "SOURCE_MEASUREMENT_CLOCK_MISMATCH",
        ),
        ({"frame": FRAME}, "SOURCE_FRAME_MISMATCH"),
        (
            {"measurements": (MeasurementSpec("synthetic-input", "other"),)},
            "SOURCE_UNIT_MISMATCH",
        ),
    ],
)
def test_input_contract_mismatch_is_rejected(
    changes: dict[str, Any], reason: str
) -> None:
    expected = replace(SCHEMA, sources=(replace(SOURCE, **changes),))
    assert assess(target(), expected=expected).reason == reason


def test_actual_measurement_clock_must_match_declaration_and_absence_is_explicit() -> (
    None
):
    source = replace(observation(), measurement_clock="unexpected")
    assert (
        assess(with_result(target(), provenance=(source,))).reason
        == "SOURCE_MEASUREMENT_CLOCK_MISMATCH"
    )
    assert (
        assess_dock(replace(dock(), report=DockReport("synthetic-dock", source))).reason
        == "MEASUREMENT_CLOCK_MISMATCH"
    )
    without_time = replace(observation(), measured_at=None, measurement_clock=None)
    schema = replace(SOURCE, measurement_clock=None)
    declared = DeclaredDock(DockReport("synthetic-dock", without_time), schema)
    assert assess_dock(declared, expected=schema).available
    assert not assess_dock(declared, expected=schema).source_age_verified
    assert (
        assess_dock(replace(declared, report=dock().report), expected=schema).reason
        == "MEASUREMENT_CLOCK_MISMATCH"
    )


@pytest.mark.parametrize("status", list(SensorStatus))
def test_unavailable_statuses_need_no_fabricated_measurement_source_timestamp(
    status: SensorStatus,
) -> None:
    for value in (assess(target(status)), assess_dock(dock(status))):
        assert value.available == (status is SensorStatus.AVAILABLE)
        if status is not SensorStatus.AVAILABLE:
            assert value.reason == status.name and value.report is None
            assert value.error is (
                ERROR if status in (SensorStatus.INVALID, SensorStatus.ERROR) else None
            )


@pytest.mark.parametrize("field", ["started_at", "completed_at", "received_at"])
def test_known_future_local_timestamps_rejected_on_unhealthy_records(
    field: str,
) -> None:
    value = target(SensorStatus.ERROR)
    if field == "received_at":
        value = with_result(value, received_at=13)
    elif field == "completed_at":
        value = with_result(
            value,
            processing=ProcessingMetadata("synthetic-processor", 10, 13),
            received_at=None,
        )
    else:
        value = with_result(
            value, processing=ProcessingMetadata("synthetic-processor", 13, None)
        )
    assert not assess(value).available
    assert assess(value).reason.startswith("FUTURE_")
    failed_dock = dock(SensorStatus.ERROR)
    failed_dock = replace(
        failed_dock,
        report=replace(
            failed_dock.report,
            observation=replace(failed_dock.report.observation, received_at=13),
        ),
    )
    assert assess_dock(failed_dock).reason == "FUTURE_RECEIPT"


@pytest.mark.parametrize("field", ["now", "max_receipt_age", "max_result_age"])
@pytest.mark.parametrize(
    "bad", [True, -1, float("nan"), float("inf"), 10**1000, -(10**1000)]
)
def test_invalid_times_and_budgets_are_never_assessed_as_healthy(
    field: str, bad: Any
) -> None:
    with pytest.raises((TypeError, ValueError)):
        assess(target(), **{field: bad})


@pytest.mark.parametrize(
    "now,reason", [(11, None), (12, None), (12.001, "STALE_RESULT")]
)
def test_age_boundary_and_reprocessing_keep_original_input_age(
    now: float, reason: str | None
) -> None:
    assert assess(target(), now=now).reason == reason
    value = with_result(
        target(),
        processing=ProcessingMetadata("synthetic-processor", 15, 15),
        received_at=15,
    )
    assert assess(value, now=15).reason == "SOURCE_STALE"


def test_optional_dock_disabled_by_default_without_source_contract_or_protocol() -> (
    None
):
    assert (
        dock_data_availability(
            dock(), now_clock=CLOCK, now=12, max_receipt_age=2
        ).reason
        == "DOCK_DISABLED"
    )
    assert (
        dock_data_availability(None, now_clock=CLOCK, now=0, max_receipt_age=1).reason
        == "DOCK_DISABLED"
    )
    with pytest.raises(ValueError):
        dock_data_availability(
            dock(), enabled=True, now_clock=CLOCK, now=12, max_receipt_age=2
        )
    assert assess_dock(None).reason == "MISSING_DOCK"
    assert assess(None).reason == "MISSING_TARGET"


@pytest.mark.parametrize(
    "flags,reason",
    [
        ({"cancelled": True}, "CANCELLED"),
        ({"shutdown": True}, "SHUTDOWN"),
        ({"cancelled": True, "shutdown": True}, "SHUTDOWN"),
    ],
)
def test_cancellation_shutdown_do_not_expose_current_or_mismatched_data(
    flags: dict[str, Any], reason: str
) -> None:
    assert assess(target(), **flags).reason == reason
    assert assess_dock(dock(), **flags).reason == reason
    assert (
        assess(target(), now_clock=replace(CLOCK, epoch_id="other"), **flags).reason
        == reason
    )


@pytest.mark.parametrize("options", [{"expected": None}, {"now_clock": None}])
def test_expected_contract_and_now_clock_are_required(options: dict[str, Any]) -> None:
    with pytest.raises(TypeError):
        assess(None, **options)


def test_wrong_envelope_types_and_wrong_expected_dock_type_rejected() -> None:
    with pytest.raises(TypeError):
        assess(cast(Any, dock()))
    with pytest.raises(TypeError):
        assess_dock(cast(Any, target()))
    with pytest.raises(TypeError):
        assess_dock(None, expected=SCHEMA)


def test_new_data_cannot_fallback_to_earlier_healthy_result() -> None:
    assert assess(target()).available and assess_dock(dock()).available
    assert assess(target(SensorStatus.ERROR)).report is None
    assert assess_dock(dock(SensorStatus.ERROR)).report is None


def test_new_contracts_and_envelopes_are_immutable() -> None:
    for value, field in (
        (CLOCK, "epoch_id"),
        (FRAME, "origin_id"),
        (INPUT[0], "unit"),
        (SOURCE, "frame"),
        (SCHEMA, "sources"),
        (target(), "contract"),
        (dock(), "report"),
    ):
        with pytest.raises(FrozenInstanceError):
            setattr(value, field, None)
