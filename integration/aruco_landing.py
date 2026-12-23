"""Bridge pixel-space ArUco results to passive landing interfaces."""

from landing_interfaces.contracts import LandingTargetReport
from landing_interfaces.exchange import (
    ClockDomain,
    DeclaredTarget,
    MeasurementSpec,
    ObservationContract,
    ReferenceFrame,
    ResultContract,
)
from perception.contracts import PerceptionResult
from sensors.contracts import SensorIdentity, SensorStatus


def aruco_landing_contract(
    *,
    source_identity: SensorIdentity,
    receipt_clock: ClockDomain,
    image_space_id: str,
) -> ResultContract:
    """Declare the agreed pixel schema, independently of result payloads.

    image_space_id identifies one agreed image geometry. Callers must use a
    different identity when resizing, cropping or changing the image origin.
    This contract provides no camera calibration or physical frame transform.
    """
    source = ObservationContract(
        identity=source_identity,
        receipt_clock=receipt_clock,
        measurements=(
            MeasurementSpec("image_width", "px"),
            MeasurementSpec("image_height", "px"),
        ),
    )

    output = [
        MeasurementSpec("marker_id", "id"),
        MeasurementSpec("center_x", "px"),
        MeasurementSpec("center_y", "px"),
        MeasurementSpec("offset_x", "px"),
        MeasurementSpec("offset_y", "px"),
    ]
    for index in range(4):
        output.extend(
            (
                MeasurementSpec(f"corner_{index}_x", "px"),
                MeasurementSpec(f"corner_{index}_y", "px"),
            )
        )

    return ResultContract(
        frame=ReferenceFrame(
            frame_id="image-pixels",
            definition_id="top-left-x-right-y-down-v1",
            origin_id=image_space_id,
            axes=("x", "y"),
        ),
        receipt_clock=receipt_clock,
        measurements=tuple(output),
        sources=(source,),
    )


def declare_aruco_target(
    result: PerceptionResult,
    *,
    marker_id: int,
    contract: ResultContract,
) -> DeclaredTarget:
    """Wrap an unchanged result without assessing freshness or permitting flight.

    The marker identity must agree with an available result. Missing results
    retain the requested identity but expose no target measurements.
    Consumers must call target_data_availability() with their agreed contract.
    """
    if not isinstance(result, PerceptionResult):
        raise TypeError("Expected a PerceptionResult.")
    if not isinstance(contract, ResultContract):
        raise TypeError("Expected a ResultContract.")
    if isinstance(marker_id, bool) or not isinstance(marker_id, int):
        raise TypeError("Marker ID must be an integer.")
    if not 0 <= marker_id < 50:
        raise ValueError("Marker ID must be between 0 and 49.")

    if result.status is SensorStatus.AVAILABLE:
        marker = next(
            (item for item in result.measurements if item.name == "marker_id"),
            None,
        )
        if (
            marker is None
            or marker.unit != "id"
            or isinstance(marker.value, bool)
            or not isinstance(marker.value, int)
            or marker.value != marker_id
        ):
            raise ValueError("Target identity contradicts the detected marker.")

    return DeclaredTarget(
        report=LandingTargetReport(
            target_id=f"aruco:DICT_4X4_50:{marker_id}",
            frame_id=contract.frame.frame_id,
            result=result,
        ),
        contract=contract,
    )