"""Package a declared ArUco detection using passive perception contracts."""

from perception.aruco_target import ArucoTarget
from perception.contracts import PerceptionResult, ProcessingMetadata
from sensors.contracts import (
    SensorMeasurement,
    SensorObservation,
    SensorStatus,
)


def aruco_result(
    target: ArucoTarget | None,
    *,
    source: SensorObservation,
    processing: ProcessingMetadata,
    result_id: str,
) -> PerceptionResult:
    """Package a detection and its original frame provenance.

    The caller must supply the observation for the exact frame processed.
    This adapter samples no clock and makes no freshness or landing claim.
    Coordinates are pixels: x rightward, y downward, origin at top-left.
    """
    if target is not None and not isinstance(target, ArucoTarget):
        raise TypeError("Expected an ArucoTarget or None.")
    if not isinstance(source, SensorObservation):
        raise TypeError("Expected a SensorObservation.")
    if not isinstance(processing, ProcessingMetadata):
        raise TypeError("Expected ProcessingMetadata.")
    if source.status is not SensorStatus.AVAILABLE:
        raise ValueError("Detection requires an available source observation.")
    if (
        source.received_at is None
        or processing.started_at is None
        or processing.completed_at is None
        or source.received_at > processing.started_at
    ):
        raise ValueError(
            "Completed processing must start at or after source receipt."
        )

    measurements = ()
    if target is not None:
        dimensions = {item.name: item for item in source.measurements}
        width = dimensions.get("image_width")
        height = dimensions.get("image_height")
        if (
            width is None
            or height is None
            or width.unit != "px"
            or height.unit != "px"
        ):
            raise ValueError("Source image dimensions must be supplied in pixels.")

        offset_x, offset_y = target.image_center_offset_px(
            width=width.value,
            height=height.value,
        )
        center_x, center_y = target.center_px
        values = [
            SensorMeasurement("marker_id", target.marker_id, "id"),
            SensorMeasurement("center_x", center_x, "px"),
            SensorMeasurement("center_y", center_y, "px"),
            SensorMeasurement("offset_x", offset_x, "px"),
            SensorMeasurement("offset_y", offset_y, "px"),
        ]
        for index, (x, y) in enumerate(target.corners_px):
            values.extend(
                (
                    SensorMeasurement(f"corner_{index}_x", x, "px"),
                    SensorMeasurement(f"corner_{index}_y", y, "px"),
                )
            )
        measurements = tuple(values)

    return PerceptionResult(
        result_id=result_id,
        status=(
            SensorStatus.AVAILABLE
            if target is not None
            else SensorStatus.MISSING
        ),
        processing=processing,
        provenance=(source,),
        measurements=measurements,
    )