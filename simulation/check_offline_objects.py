"""Inspect selected local video frames using an optional object detector.

No camera, transport, flight commands or automatic model downloads.
Predictions do not establish distance, collision risk or safe paths.
"""

import argparse
import json
import math
import sys
from pathlib import Path

import cv2

from perception.offline_video_source import open_video_frames


MODEL_NAME = "fasterrcnn_resnet50_fpn_v2"
WEIGHTS_NAME = "COCO_V1"
SELECTED_CLASSES = {"person", "car"}


def _frame_index(value: str) -> int:
    index = int(value)
    if index < 0:
        raise argparse.ArgumentTypeError(
            "Frame indices must be nonnegative."
        )
    return index


def _score_threshold(value: str) -> float:
    threshold = float(value)
    if not math.isfinite(threshold) or not 0 <= threshold <= 1:
        raise argparse.ArgumentTypeError(
            "Score threshold must be finite and between 0 and 1."
        )
    return threshold


def _load_detector(weights_path: Path):
    """Load a local state dictionary without downloading model weights."""
    try:
        import torch
        import torchvision
        from PIL import Image
        from torchvision.models.detection import (
            FasterRCNN_ResNet50_FPN_V2_Weights,
            fasterrcnn_resnet50_fpn_v2,
        )
    except ImportError as error:
        raise RuntimeError(
            "Optional detector dependencies are unavailable. "
            "Use the drone-obstacle-review environment."
        ) from error

    weights = FasterRCNN_ResNet50_FPN_V2_Weights.COCO_V1
    model = fasterrcnn_resnet50_fpn_v2(
        weights=None,
        weights_backbone=None,
    )
    state = torch.load(
        weights_path,
        map_location="cpu",
        weights_only=True,
    )
    model.load_state_dict(state, strict=True)
    model.to("cpu").eval()

    transform = weights.transforms()
    categories = weights.meta["categories"]

    def predict(frame):
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        tensor = transform(Image.fromarray(rgb))

        with torch.inference_mode():
            prediction = model([tensor])[0]

        return [
            {
                "label": categories[int(label)],
                "score": float(score),
                "box_xyxy_original_px": [float(value) for value in box],
            }
            for box, label, score in zip(
                prediction["boxes"],
                prediction["labels"],
                prediction["scores"],
            )
        ]

    versions = {
        "torch": torch.__version__,
        "torchvision": torchvision.__version__,
        "opencv": cv2.__version__,
    }
    return predict, versions


def _select_predictions(predictions, threshold, width, height):
    """Validate detector output before filtering and displaying candidates."""
    selected = []

    for prediction in predictions:
        label = prediction["label"]
        score = prediction["score"]
        box = prediction["box_xyxy_original_px"]

        if (
            isinstance(score, bool)
            or not isinstance(score, (int, float))
            or not math.isfinite(score)
            or not 0 <= score <= 1
        ):
            raise ValueError("Detector returned an invalid score.")

        if not isinstance(box, (list, tuple)) or len(box) != 4:
            raise ValueError("Detector returned an invalid box.")

        if any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            for value in box
        ):
            raise ValueError("Detector returned non-finite box coordinates.")

        x1, y1, x2, y2 = box
        if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
            raise ValueError("Detector box is outside the decoded image.")

        if label in SELECTED_CLASSES and score >= threshold:
            selected.append({
                "id": len(selected) + 1,
                "label": label,
                "score": float(score),
                "box_xyxy_original_px": list(box),
            })

    return selected


def _write_json(path, value):
    path.write_text(
        json.dumps(value, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def _save_frame(output, index, frame, detections, threshold):
    height, width = frame.shape[:2]
    annotated = frame.copy()

    for detection in detections:
        x1, y1, x2, y2 = [
            round(value)
            for value in detection["box_xyxy_original_px"]
        ]
        color = (
            (0, 255, 0)
            if detection["label"] == "person"
            else (0, 255, 255)
        )
        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 3)

        text = (
            f"#{detection['id']} {detection['label']} "
            f"{detection['score']:.2f}"
        )
        for ink, thickness in (((0, 0, 0), 4), (color, 1)):
            cv2.putText(
                annotated,
                text,
                (x1, max(22, y1 - 7)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                ink,
                thickness,
            )

    stem = f"frame_{index:06d}"
    if not cv2.imwrite(str(output / f"{stem}.jpg"), annotated):
        raise OSError("Could not save annotated image.")

    _write_json(
        output / f"{stem}.json",
        {
            "frame_index": index,
            "original_width": width,
            "original_height": height,
            "score_threshold": threshold,
            "detections": detections,
            "distance_verified": False,
            "safe_path_verified": False,
        },
    )


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Inspect selected video frames without flight authority."
    )
    parser.add_argument("video", type=Path)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--frames",
        nargs="+",
        type=_frame_index,
        required=True,
    )
    parser.add_argument(
        "--score-threshold",
        type=_score_threshold,
        required=True,
    )
    args = parser.parse_args([] if argv is None else argv)

    if not args.video.is_file():
        parser.error(f"Video not found: {args.video}")
    if not args.weights.is_file():
        parser.error(f"Local weights not found: {args.weights}")
    if args.output.exists():
        parser.error("Output path already exists; choose a new directory.")
    if len(set(args.frames)) != len(args.frames):
        parser.error("Frame indices must not contain duplicates.")

    wanted = set(args.frames)
    completed = []

    try:
        print("Loading local model weights on CPU...", flush=True)
        predict, versions = _load_detector(args.weights)
        args.output.mkdir(parents=True, exist_ok=False)

        with open_video_frames(args.video) as frames:
            for index, frame in enumerate(frames):
                if index not in wanted:
                    continue

                print(f"Processing frame {index}...", flush=True)
                height, width = frame.shape[:2]
                detections = _select_predictions(
                    predict(frame),
                    args.score_threshold,
                    width,
                    height,
                )
                _save_frame(
                    args.output,
                    index,
                    frame,
                    detections,
                    args.score_threshold,
                )
                completed.append(index)

                people = sum(
                    item["label"] == "person" for item in detections
                )
                cars = sum(
                    item["label"] == "car" for item in detections
                )
                print(f"  Predictions: person={people}, car={cars}")

                if len(completed) == len(wanted):
                    break

        missing = sorted(wanted - set(completed))
        if missing:
            raise ValueError(
                f"Requested frames unavailable: {missing}. "
                "The reader ended before delivering them."
            )

        _write_json(
            args.output / "run.json",
            {
                "status": "completed",
                "video_path": str(args.video.resolve()),
                "weights_path": str(args.weights.resolve()),
                "model": MODEL_NAME,
                "declared_weights": WEIGHTS_NAME,
                "device": "cpu",
                "versions": versions,
                "selected_classes": sorted(SELECTED_CLASSES),
                "score_threshold": args.score_threshold,
                "requested_frames": sorted(wanted),
                "completed_frames": completed,
                "note": (
                    "Predictions only; no verified object counts, "
                    "source-age assessment or flight authority."
                ),
            },
        )

    except (OSError, ValueError, RuntimeError, TypeError, KeyError, cv2.error) as error:
        parser.exit(
            1,
            f"Offline object check failed: {error}\n"
            "Partial files may remain; a completed run requires run.json.\n",
        )

    print(f"Completed: {args.output}")
    print("Object candidates only; no distance or safe-path assessment.")


if __name__ == "__main__":
    main(sys.argv[1:])