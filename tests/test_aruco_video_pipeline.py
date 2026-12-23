import time
from uuid import uuid4

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from integration.aruco_landing import (
    aruco_landing_contract,
    declare_aruco_target,
)
from landing_interfaces.exchange import ClockDomain, target_data_availability
from perception.aruco_result import aruco_result
from perception.aruco_target import find_aruco_target
from perception.contracts import ProcessingMetadata
from perception.offline_video_source import open_timestamped_video_frames
from sensors.contracts import (
    SensorIdentity,
    SensorMeasurement,
    SensorObservation,
    SensorStatus,
)


def test_decoded_video_to_passive_landing_assessment(tmp_path):
    path = tmp_path / "targets.avi"
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)

    writer = cv2.VideoWriter(
        str(path),
        cv2.VideoWriter_fourcc(*"MJPG"),
        30.0,
        (320, 240),
    )
    if not writer.isOpened():
        writer.release()
        pytest.skip("MJPG video writer is unavailable.")

    # Expected target, another ID, then no marker.
    try:
        for marker_id in (7, 8, None):
            gray = np.full((240, 320), 255, dtype=np.uint8)
            if marker_id is not None:
                gray[60:180, 100:220] = cv2.aruco.generateImageMarker(
                    dictionary, marker_id, 120
                )
            writer.write(cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR))
    finally:
        writer.release()

    identity = SensorIdentity(
        "decoded-frame", "decoded-video", str(path)
    )
    clock = ClockDomain("local-monotonic", uuid4().hex)
    contract = aruco_landing_contract(
        source_identity=identity,
        receipt_clock=clock,
        image_space_id="test-original-320x240",
    )
    outcomes = []

    with open_timestamped_video_frames(path) as frames:
        for index, frame in enumerate(frames, start=1):
            source = SensorObservation(
                identity=identity,
                received_at=frame.received_at,
                status=SensorStatus.AVAILABLE,
                measurements=(
                    SensorMeasurement("image_width", 320, "px"),
                    SensorMeasurement("image_height", 240, "px"),
                ),
                message_id=f"frame-{index}",
            )
            started_at = time.monotonic()
            pixels = frame.get_fresh_pixels(
                now=started_at, max_age_s=60.0
            )
            assert pixels is not None
            target = find_aruco_target(pixels, expected_id=7)
            completed_at = time.monotonic()

            result = aruco_result(
                target,
                source=source,
                processing=ProcessingMetadata(
                    "aruco-4x4-50", started_at, completed_at
                ),
                result_id=f"frame-{index}",
            )
            declared = declare_aruco_target(
                result, marker_id=7, contract=contract
            )
            assessment = target_data_availability(
                declared,
                expected=contract,
                now_clock=clock,
                expected_target_id="aruco:DICT_4X4_50:7",
                expected_processor_id="aruco-4x4-50",
                now=time.monotonic(),
                max_receipt_age=60.0,
                max_result_age=60.0,
            )

            assert result.provenance[0].received_at == frame.received_at
            assert not assessment.source_age_verified
            outcomes.append((assessment.available, assessment.reason))

    assert outcomes == [
        (True, None),
        (False, "MISSING"),
        (False, "MISSING"),
    ]