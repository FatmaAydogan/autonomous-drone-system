"""Preview local video frames without sending flight commands."""

import argparse
import time
from pathlib import Path
from uuid import uuid4

import cv2
import numpy as np

from integration.aruco_landing import (
    aruco_landing_contract,
    declare_aruco_target,
)
from landing_interfaces.exchange import ClockDomain, target_data_availability
from perception.aruco_result import aruco_result
from perception.aruco_target import find_aruco_target
from perception.contracts import ProcessingMetadata
from perception.green_region import find_green_region
from perception.offline_video_source import open_timestamped_video_frames
from sensors.contracts import (
    SensorIdentity,
    SensorMeasurement,
    SensorObservation,
    SensorStatus,
)


WINDOW_NAME = "Offline video preview"
MAX_AGE_S = 2.0
DISPLAY_DELAY_MS = 33


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Preview a local video with local receipt-age information."
    )
    parser.add_argument("video_path", type=Path)

    detection = parser.add_mutually_exclusive_group()
    detection.add_argument(
        "--detect-green",
        action="store_true",
        help="Highlight the largest synthetic green region.",
    )
    detection.add_argument(
        "--aruco-id",
        type=int,
        help="Find one target ID from the DICT_4X4_50 dictionary (0..49).",
    )
    args = parser.parse_args(argv)

    if args.aruco_id is not None and not 0 <= args.aruco_id < 50:
        parser.error("--aruco-id must be between 0 and 49.")

    count = 0
    window_created = False
    detection_enabled = args.detect_green or args.aruco_id is not None
    receipt_clock = ClockDomain("local-monotonic", uuid4().hex)

    try:
        with open_timestamped_video_frames(args.video_path) as frames:
            for count, frame in enumerate(frames, start=1):
                now = time.monotonic()
                pixels = frame.get_fresh_pixels(
                    now=now,
                    max_age_s=MAX_AGE_S,
                )

                region = None
                target = None
                detection_status = "disabled"

                if detection_enabled:
                    if pixels is None:
                        detection_status = "skipped: stale frame"
                    else:
                        if args.detect_green:
                            region = find_green_region(pixels)
                        else:
                            height, width = pixels.shape[:2]
                            source = SensorObservation(
                                identity=SensorIdentity(
                                    "decoded-frame",
                                    "decoded-video",
                                    str(args.video_path.resolve()),
                                ),
                                received_at=frame.received_at,
                                status=SensorStatus.AVAILABLE,
                                measurements=(
                                    SensorMeasurement(
                                        "image_width", width, "px"
                                    ),
                                    SensorMeasurement(
                                        "image_height", height, "px"
                                    ),
                                ),
                                message_id=f"frame-{count}",
                            )
                            contract = aruco_landing_contract(
                                source_identity=source.identity,
                                receipt_clock=receipt_clock,
                                image_space_id=(
                                    f"{args.video_path.resolve()}"
                                    f":original:{width}x{height}"
                                ),
                            )

                            started_at = now
                            target = find_aruco_target(
                                pixels,
                                expected_id=args.aruco_id,
                            )
                            completed_at = time.monotonic()

                            result = aruco_result(
                                target,
                                source=source,
                                processing=ProcessingMetadata(
                                    processor_id="aruco-4x4-50",
                                    started_at=started_at,
                                    completed_at=completed_at,
                                ),
                                result_id=f"frame-{count}",
                            )
                            declared = declare_aruco_target(
                                result,
                                marker_id=args.aruco_id,
                                contract=contract,
                            )
                            assessment = target_data_availability(
                                declared,
                                expected=contract,
                                now_clock=receipt_clock,
                                expected_target_id=(
                                    f"aruco:DICT_4X4_50:{args.aruco_id}"
                                ),
                                expected_processor_id="aruco-4x4-50",
                                now=time.monotonic(),
                                max_receipt_age=MAX_AGE_S,
                                max_result_age=MAX_AGE_S,
                            )

                            if assessment.available:
                                detection_status = "found"
                            else:
                                target = None
                                detection_status = (
                                    "not found"
                                    if assessment.reason == "MISSING"
                                    else f"rejected: {assessment.reason}"
                                )

                        # Recheck receipt age after processing and assessment.
                        now = time.monotonic()
                        pixels = frame.get_fresh_pixels(
                            now=now,
                            max_age_s=MAX_AGE_S,
                        )
                        if pixels is None:
                            region = None
                            target = None
                            detection_status = "skipped: stale frame"
                        elif detection_status == "disabled":
                            found = region is not None or target is not None
                            detection_status = "found" if found else "not found"

                if pixels is None:
                    display = np.zeros_like(frame.pixels)
                    status = "stale | image hidden"
                else:
                    display = pixels.copy()
                    status = "available"

                    if region is not None:
                        x, y, width, height = region
                        cv2.rectangle(
                            display,
                            (x, y),
                            (x + width - 1, y + height - 1),
                            (0, 255, 255),
                            2,
                        )

                    if target is not None:
                        corners = np.rint(
                            np.array(target.corners_px)
                        ).astype(np.int32)
                        cv2.polylines(
                            display,
                            [corners.reshape(-1, 1, 2)],
                            True,
                            (0, 255, 255),
                            2,
                        )
                        center = tuple(
                            int(round(value)) for value in target.center_px
                        )
                        cv2.drawMarker(
                            display,
                            center,
                            (0, 0, 255),
                            cv2.MARKER_CROSS,
                            16,
                            2,
                        )

                lines = (
                    f"Frame {count} | Receipt status: {status}",
                    f"Local receipt age: {now - frame.received_at:.3f} s",
                    "Capture age unknown | Q or Esc: exit",
                )
                if args.detect_green:
                    lines += (f"Green region: {detection_status}",)
                elif args.aruco_id is not None:
                    lines += (
                        f"ArUco ID {args.aruco_id}: {detection_status}",
                    )
                    if target is not None:
                        x, y = target.center_px
                        image_height, image_width = display.shape[:2]
                        offset_x, offset_y = target.image_center_offset_px(
                            width=image_width,
                            height=image_height,
                        )
                        lines += (
                            f"Center: ({x:.1f}, {y:.1f}) px | Image coordinates",
                            f"Offset: dx={offset_x:+.1f}, dy={offset_y:+.1f} px",
                        )

                for index, text in enumerate(lines, start=1):
                    position = (10, 25 * index)

                    # Draw a dark outline beneath the white text.
                    cv2.putText(
                        display,
                        text,
                        position,
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.5,
                        (0, 0, 0),
                        3,
                        cv2.LINE_AA,
                    )
                    cv2.putText(
                        display,
                        text,
                        position,
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.5,
                        (255, 255, 255),
                        1,
                        cv2.LINE_AA,
                    )

                if not window_created:
                    cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_NORMAL)
                    window_created = True

                cv2.imshow(WINDOW_NAME, display)
                key = cv2.waitKey(DISPLAY_DELAY_MS) & 0xFF

                if key in (ord("q"), ord("Q"), 27):
                    break

                if cv2.getWindowProperty(
                    WINDOW_NAME, cv2.WND_PROP_VISIBLE
                ) < 1:
                    break

        if count == 0:
            parser.exit(1, "Video preview failed: no frames were decoded.\n")

    except (OSError, ValueError, cv2.error) as error:
        parser.exit(1, f"Video preview failed: {error}\n")
    finally:
        if window_created:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()