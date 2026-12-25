"""Compare partial manual references with saved predictions; no model required."""

import argparse
import json
import math
from pathlib import Path


def _number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number.")
    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite:
        raise ValueError(f"{name} must be a finite number.")
    return float(value)


def _threshold(value, name):
    value = _number(value, name)
    if not 0 <= value <= 1:
        raise ValueError(f"{name} must be between 0 and 1.")
    return value


def _metadata(document):
    if not isinstance(document, dict):
        raise ValueError("Each input must be a JSON object.")
    for key in ("frame_index", "original_width", "original_height"):
        value = document.get(key)
        if type(value) is not int or value < (0 if key == "frame_index" else 1):
            raise ValueError(f"Invalid {key}.")
    return tuple(document[key] for key in
                 ("frame_index", "original_width", "original_height"))


def _rows(document, key, width, height, predictions=False):
    rows = document.get(key)
    if not isinstance(rows, list):
        raise ValueError(f"{key} must be a list.")
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError(f"Each {key} entry must be an object.")
        identity = row.get("id")
        if (type(identity) not in (str, int) or identity == ""
                or identity in seen):
            raise ValueError(f"Invalid or duplicate {key} ID.")
        seen.add(identity)
        if row.get("label") not in ("person", "car"):
            raise ValueError("Only person and car labels are supported.")
        box = row.get("box_xyxy_original_px")
        if not isinstance(box, list) or len(box) != 4:
            raise ValueError("Each box must contain four coordinates.")
        x1, y1, x2, y2 = [_number(v, "coordinate") for v in box]
        if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
            raise ValueError("Box must be nonempty and inside the original image.")
        if predictions:
            _threshold(row.get("score"), "score")
    return rows


def box_iou(a, b):
    """IoU of validated continuous xyxy boxes, without a pixel +1 term."""
    intersection = (max(0, min(a[2], b[2]) - max(a[0], b[0]))
                    * max(0, min(a[3], b[3]) - max(a[1], b[1])))
    union = ((a[2] - a[0]) * (a[3] - a[1])
             + (b[2] - b[0]) * (b[3] - b[1]) - intersection)
    return intersection / union


def match_documents(references, predictions, *, score_threshold=0.40,
                    iou_threshold=0.50):
    """Score-ordered greedy matching, with stable input-order tie breaking."""
    score_threshold = _threshold(score_threshold, "score_threshold")
    iou_threshold = _threshold(iou_threshold, "iou_threshold")
    frame, width, height = _metadata(references)
    if (frame, width, height) != _metadata(predictions):
        raise ValueError("Input frame index and original dimensions must agree.")
    refs = _rows(references, "objects", width, height)
    preds = _rows(predictions, "detections", width, height, predictions=True)
    declared_floor = predictions.get("score_threshold")
    if declared_floor is not None:
        declared_floor = _threshold(declared_floor, "stored score_threshold")
        if score_threshold < declared_floor:
            raise ValueError("Requested score threshold is below the stored prediction floor.")
    eligible = sorted((p for p in preds if p["score"] >= score_threshold),
                      key=lambda p: -p["score"])
    used_refs, used_preds, matches = set(), set(), []
    for prediction in eligible:
        options = [(box_iou(reference["box_xyxy_original_px"],
                            prediction["box_xyxy_original_px"]), reference)
                   for reference in refs
                   if reference["id"] not in used_refs
                   and reference["label"] == prediction["label"]]
        if not options:
            continue
        overlap, reference = max(options, key=lambda item: item[0])
        if overlap >= iou_threshold:
            used_refs.add(reference["id"])
            used_preds.add(prediction["id"])
            matches.append({"reference_id": reference["id"],
                            "prediction_id": prediction["id"],
                            "label": reference["label"],
                            "score": prediction["score"], "iou": overlap})
    return {
        "frame_index": frame, "original_width": width, "original_height": height,
        "score_threshold": score_threshold, "iou_threshold": iou_threshold,
        "method": "Descending score; highest-IoU available same-class reference; one-to-one",
        "tie_breaking": "Original input order for equal scores or equal IoUs",
        "reference_count": len(refs), "eligible_prediction_count": len(eligible),
        "matched_reference_count": len(matches), "matches": matches,
        "unmatched_reference_ids": [r["id"] for r in refs if r["id"] not in used_refs],
        "prediction_ids_outside_selected_matches":
            [p["id"] for p in eligible if p["id"] not in used_preds],
        "reference_status": references.get("status", "unspecified"),
        "reference_scope": "objects list only; deferred and uncertain entries excluded",
        "full_frame_precision_recall_computed": False,
        "limitation": "Partial-reference comparison only. Unmatched predictions are not false positives by default. Unmatched draft references require review.",
    }


def _load(path):
    def unique_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    def reject_constant(value):
        raise ValueError(f"Non-standard JSON constant: {value}")

    return json.loads(
        path.read_text(encoding="utf-8"),
        object_pairs_hook=unique_keys,
        parse_constant=reject_constant,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("references", type=Path)
    parser.add_argument("predictions", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--score-threshold", type=float, default=0.40)
    parser.add_argument("--iou-threshold", type=float, default=0.50)
    args = parser.parse_args(argv)
    try:
        report = match_documents(_load(args.references), _load(args.predictions),
                                 score_threshold=args.score_threshold,
                                 iou_threshold=args.iou_threshold)
        report["reference_file"] = str(args.references)
        report["prediction_file"] = str(args.predictions)
        # Serialize before creating a file so invalid report data leaves no output.
        encoded_report = json.dumps(report, indent=2, allow_nan=False) + "\n"
        # Exclusive creation protects existing reports and input files.
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(encoded_report)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Error: {error}\n")
    print(f"Matched references: {report['matched_reference_count']}/{report['reference_count']}")
    print("Unmatched reference IDs:", report["unmatched_reference_ids"])
    print("Saved:", args.output)
    print("Partial references only; no full-frame precision or recall.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
