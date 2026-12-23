from dataclasses import replace

import pytest

pytest.importorskip("cv2")
pytest.importorskip("numpy")

from integration.aruco_landing import (
    aruco_landing_contract,
    declare_aruco_target,
)
from landing_interfaces.exchange import ClockDomain, target_data_availability
from perception.aruco_result import aruco_result
from perception.aruco_target import ArucoTarget
from perception.contracts import ProcessingMetadata
from sensors.contracts import (
    SensorIdentity,
    SensorMeasurement,
    SensorObservation,
    SensorStatus,
)


@pytest.fixture
def scene():
    identity = SensorIdentity(
        "decoded-frame", "decoded-video", "test-video"
    )
    clock = ClockDomain("local-monotonic", "test-session")
    source = SensorObservation(
        identity=identity,
        received_at=10.0,
        status=SensorStatus.AVAILABLE,
        measurements=(
            SensorMeasurement("image_width", 200, "px"),
            SensorMeasurement("image_height", 100, "px"),
        ),
        message_id="frame-1",
    )
    result = aruco_result(
        ArucoTarget(
            marker_id=7,
            corners_px=((20, 20), (60, 20), (60, 60), (20, 60)),
        ),
        source=source,
        processing=ProcessingMetadata("aruco-4x4-50", 10.5, 11.0),
        result_id="frame-1",
    )
    contract = aruco_landing_contract(
        source_identity=identity,
        receipt_clock=clock,
        image_space_id="test-video-original-200x100",
    )
    value = declare_aruco_target(result, marker_id=7, contract=contract)
    return value, contract, clock


def assess(scene, **changes):
    value, contract, clock = scene
    options = {
        "expected": contract,
        "now_clock": clock,
        "expected_target_id": "aruco:DICT_4X4_50:7",
        "expected_processor_id": "aruco-4x4-50",
        "now": 11.0,
        "max_receipt_age": 2.0,
        "max_result_age": 5.0,
    }
    options.update(changes)
    return target_data_availability(value, **options)


def test_current_result_preserves_original_payload_and_source(scene):
    value, _, _ = scene

    assessment = assess(scene)

    assert assessment.available
    assert assessment.report is value.report
    assert assessment.report.result is value.report.result
    assert assessment.report.result.provenance[0].received_at == 10.0
    assert not assessment.source_age_verified


def test_target_identity_cannot_contradict_detected_id(scene):
    value, contract, _ = scene

    with pytest.raises(ValueError, match="contradicts"):
        declare_aruco_target(
            value.report.result,
            marker_id=8,
            contract=contract,
        )


def test_wrong_pixel_unit_is_rejected(scene):
    value, contract, clock = scene
    result = value.report.result
    measurements = tuple(
        replace(item, unit="m") if item.name == "center_x" else item
        for item in result.measurements
    )
    changed = declare_aruco_target(
        replace(result, measurements=measurements),
        marker_id=7,
        contract=contract,
    )

    assessment = assess((changed, contract, clock))

    assert not assessment.available
    assert assessment.reason == "UNIT_MISMATCH"
    assert assessment.report is None


def test_result_cannot_rejuvenate_old_frame(scene):
    assessment = assess(scene, now=12.1)

    assert not assessment.available
    assert assessment.reason == "SOURCE_STALE"
    assert assessment.report is None


def test_different_clock_session_is_rejected_before_age_checks(scene):
    _, _, clock = scene
    assessment = assess(
        scene,
        now_clock=replace(clock, epoch_id="another-session"),
        now=0.0,
    )

    assert not assessment.available
    assert assessment.reason == "RECEIPT_CLOCK_MISMATCH"


def test_different_image_geometry_is_rejected(scene):
    _, contract, _ = scene
    expected = replace(
        contract,
        frame=replace(contract.frame, origin_id="cropped-video"),
    )

    assessment = assess(scene, expected=expected)

    assert not assessment.available
    assert assessment.reason == "FRAME_MISMATCH"


def test_unexpected_source_is_rejected(scene):
    value, contract, clock = scene
    result = value.report.result
    source = result.provenance[0]
    wrong_source = replace(
        source,
        identity=replace(source.identity, source_id="other-video"),
    )
    changed = declare_aruco_target(
        replace(result, provenance=(wrong_source,)),
        marker_id=7,
        contract=contract,
    )

    assessment = assess((changed, contract, clock))

    assert not assessment.available
    assert assessment.reason == "SOURCE_MISMATCH"


def test_missing_detection_exposes_no_target(scene):
    value, contract, clock = scene
    missing = replace(
        value.report.result,
        status=SensorStatus.MISSING,
        measurements=(),
    )
    changed = declare_aruco_target(
        missing,
        marker_id=7,
        contract=contract,
    )

    assessment = assess((changed, contract, clock))

    assert not assessment.available
    assert assessment.reason == "MISSING"
    assert assessment.report is None


@pytest.mark.parametrize(
    ("flags", "reason"),
    [
        ({"cancelled": True}, "CANCELLED"),
        ({"shutdown": True}, "SHUTDOWN"),
    ],
)
def test_lifecycle_flags_block_current_target(scene, flags, reason):
    assessment = assess(scene, **flags)

    assert not assessment.available
    assert assessment.reason == reason
    assert assessment.report is None