import pytest

pytest.importorskip("cv2")
pytest.importorskip("numpy")

from perception.aruco_result import aruco_result
from perception.aruco_target import ArucoTarget
from perception.contracts import ProcessingMetadata, perception_availability
from sensors.contracts import (
    SensorIdentity,
    SensorMeasurement,
    SensorObservation,
    SensorStatus,
)


@pytest.fixture
def source():
    return SensorObservation(
        identity=SensorIdentity(
            "video-frame",
            "decoded-video",
            "offline-test-video",
        ),
        received_at=10.0,
        status=SensorStatus.AVAILABLE,
        measurements=(
            SensorMeasurement("image_width", 200, "px"),
            SensorMeasurement("image_height", 100, "px"),
        ),
    )


@pytest.fixture
def target():
    return ArucoTarget(
        marker_id=7,
        corners_px=((20, 20), (60, 20), (60, 60), (20, 60)),
    )


def test_result_preserves_source_and_pixel_measurements(source, target):
    processing = ProcessingMetadata("aruco-4x4-50", 10.5, 11.0)

    result = aruco_result(
        target,
        source=source,
        processing=processing,
        result_id="frame-1",
    )

    assert result.status is SensorStatus.AVAILABLE
    assert result.provenance[0] is source
    assert source.received_at == 10.0
    assert result.processing is processing
    assert result.received_at is None
    assert not result.source_age_verified

    values = {
        item.name: (item.value, item.unit)
        for item in result.measurements
    }
    assert values["marker_id"] == (7, "id")
    assert values["center_x"][0] == pytest.approx(40)
    assert values["center_x"][1] == "px"
    assert values["center_y"][0] == pytest.approx(40)
    assert values["center_y"][1] == "px"
    for index, (x, y) in enumerate(target.corners_px):
        assert values[f"corner_{index}_x"] == (x, "px")
        assert values[f"corner_{index}_y"] == (y, "px")

    assessment = perception_availability(
        result,
        now=11.0,
        max_receipt_age=2.0,
        max_result_age=1.0,
    )
    assert assessment.available
    assert assessment.result is result


def test_new_processing_does_not_refresh_old_source(source, target):
    result = aruco_result(
        target,
        source=source,
        processing=ProcessingMetadata("aruco-4x4-50", 20.0, 21.0),
        result_id="frame-1",
    )

    assessment = perception_availability(
        result,
        now=21.0,
        max_receipt_age=2.0,
        max_result_age=1.0,
    )

    assert not assessment.available
    assert assessment.reason == "SOURCE_STALE"
    assert assessment.result is None
    assert result.provenance[0].received_at == 10.0


def test_missing_target_has_no_measurements(source):
    result = aruco_result(
        None,
        source=source,
        processing=ProcessingMetadata("aruco-4x4-50", 10.5, 11.0),
        result_id="frame-1",
    )

    assert result.status is SensorStatus.MISSING
    assert result.measurements == ()
    assert result.provenance[0] is source

    assessment = perception_availability(
        result,
        now=11.0,
        max_receipt_age=2.0,
        max_result_age=1.0,
    )
    assert not assessment.available
    assert assessment.reason == "MISSING"


@pytest.mark.parametrize(
    "times",
    [(9.0, 11.0), (None, None), (10.5, None)],
)
def test_incomplete_or_inconsistent_processing_is_rejected(
    source, target, times
):
    with pytest.raises(ValueError):
        aruco_result(
            target,
            source=source,
            processing=ProcessingMetadata("aruco-4x4-50", *times),
            result_id="frame-1",
        )
def test_result_includes_offsets_for_original_image_geometry(source, target):
    result = aruco_result(
        target,
        source=source,
        processing=ProcessingMetadata("aruco-4x4-50", 10.5, 11.0),
        result_id="frame-1",
    )
    values = {item.name: item for item in result.measurements}

    assert values["offset_x"].value == pytest.approx(-59.5)
    assert values["offset_y"].value == pytest.approx(-9.5)
    assert values["offset_x"].unit == "px"
    assert values["offset_y"].unit == "px"
    assert result.provenance[0] is source

@pytest.mark.parametrize(
    "dimensions",
    [
        (SensorMeasurement("image_width", 200, "m"),
         SensorMeasurement("image_height", 100, "px")),
        (SensorMeasurement("image_width", 200, "px"),),
    ],
)
def test_offset_requires_source_dimensions_in_pixels(
    source, target, dimensions
):
    from dataclasses import replace

    with pytest.raises(ValueError, match="dimensions"):
        aruco_result(
            target,
            source=replace(source, measurements=dimensions),
            processing=ProcessingMetadata("aruco-4x4-50", 10.5, 11.0),
            result_id="frame-1",
        )