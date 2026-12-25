"""Offline CLI tests using a fake detector; no weights or network access."""

import json
from contextlib import contextmanager
from unittest.mock import Mock

import numpy as np
import pytest

from simulation import check_offline_objects as demo


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    video = tmp_path / "input.mp4"
    weights = tmp_path / "weights.pth"
    output = tmp_path / "results"

    # Contents are never decoded or loaded in these isolated tests.
    video.write_bytes(b"fake-video")
    weights.write_bytes(b"fake-weights")

    frames = [
        np.zeros((8, 8, 3), dtype=np.uint8)
        for _ in range(3)
    ]
    events = []

    @contextmanager
    def reader(path):
        assert path == video
        events.append("opened")
        try:
            yield iter(frames)
        finally:
            events.append("closed")

    predict = Mock(return_value=[
        {
            "label": "person",
            "score": 0.40,
            "box_xyxy_original_px": [1.0, 1.0, 5.0, 7.0],
        },
        {
            "label": "car",
            "score": 0.39,
            "box_xyxy_original_px": [1.0, 1.0, 6.0, 6.0],
        },
        {
            "label": "bus",
            "score": 0.99,
            "box_xyxy_original_px": [0.0, 0.0, 8.0, 8.0],
        },
    ])
    loader = Mock(return_value=(predict, {"test_backend": "fake"}))

    monkeypatch.setattr(demo, "open_video_frames", reader)
    monkeypatch.setattr(demo, "_load_detector", loader)

    return {
        "video": video,
        "weights": weights,
        "output": output,
        "frames": frames,
        "events": events,
        "predict": predict,
        "loader": loader,
    }


def options(runtime, frames=("0", "2"), threshold="0.4"):
    return [
        str(runtime["video"]),
        "--weights", str(runtime["weights"]),
        "--output", str(runtime["output"]),
        "--frames", *frames,
        "--score-threshold", threshold,
    ]


def test_selected_frames_and_threshold_boundary(runtime):
    demo.main(options(runtime))

    runtime["loader"].assert_called_once_with(runtime["weights"])
    assert runtime["predict"].call_count == 2
    assert runtime["events"] == ["opened", "closed"]

    output = runtime["output"]
    assert not (output / "frame_000001.json").exists()

    for index in (0, 2):
        record = json.loads(
            (output / f"frame_{index:06d}.json").read_text()
        )
        assert record["frame_index"] == index
        assert record["original_width"] == 8
        assert record["original_height"] == 8
        assert len(record["detections"]) == 1
        assert record["detections"][0]["label"] == "person"
        assert record["detections"][0]["score"] == 0.40
        assert record["distance_verified"] is False
        assert record["safe_path_verified"] is False
        assert (output / f"frame_{index:06d}.jpg").is_file()

    run = json.loads((output / "run.json").read_text())
    assert run["status"] == "completed"
    assert run["requested_frames"] == [0, 2]
    assert run["completed_frames"] == [0, 2]
    assert run["device"] == "cpu"

    # Drawing must not alter the source frames.
    assert all(not frame.any() for frame in runtime["frames"])


def test_zero_detections_is_a_completed_processing_run(runtime):
    runtime["predict"].return_value = []

    demo.main(options(runtime, frames=("0",)))

    record = json.loads(
        (runtime["output"] / "frame_000000.json").read_text()
    )
    assert record["detections"] == []
    assert record["safe_path_verified"] is False
    assert (runtime["output"] / "run.json").is_file()
    assert runtime["events"] == ["opened", "closed"]


@pytest.mark.parametrize("missing", ["video", "weights"])
def test_missing_input_fails_before_loading(runtime, missing):
    runtime[missing].unlink()

    with pytest.raises(SystemExit) as error:
        demo.main(options(runtime))

    assert error.value.code == 2
    runtime["loader"].assert_not_called()
    assert runtime["events"] == []
    assert not runtime["output"].exists()


def test_existing_output_is_not_overwritten(runtime):
    runtime["output"].mkdir()
    marker = runtime["output"] / "keep.txt"
    marker.write_text("existing result")

    with pytest.raises(SystemExit) as error:
        demo.main(options(runtime))

    assert error.value.code == 2
    assert marker.read_text() == "existing result"
    runtime["loader"].assert_not_called()


@pytest.mark.parametrize(
    ("frames", "threshold"),
    [
        (("-1",), "0.4"),
        (("0", "0"), "0.4"),
        (("0",), "nan"),
        (("0",), "inf"),
        (("0",), "-0.1"),
        (("0",), "1.1"),
    ],
)
def test_invalid_options_fail_before_loading(runtime, frames, threshold):
    with pytest.raises(SystemExit) as error:
        demo.main(options(runtime, frames, threshold))

    assert error.value.code == 2
    runtime["loader"].assert_not_called()
    assert runtime["events"] == []
    assert not runtime["output"].exists()


def test_unavailable_frame_does_not_publish_completed_run(runtime):
    with pytest.raises(SystemExit) as error:
        demo.main(options(runtime, frames=("0", "5")))

    assert error.value.code == 1
    assert runtime["events"] == ["opened", "closed"]
    assert (runtime["output"] / "frame_000000.json").is_file()
    assert not (runtime["output"] / "run.json").exists()


def test_detector_failure_closes_reader(runtime):
    runtime["predict"].side_effect = RuntimeError("Detector failed.")

    with pytest.raises(SystemExit) as error:
        demo.main(options(runtime))

    assert error.value.code == 1
    assert runtime["events"] == ["opened", "closed"]
    assert not (runtime["output"] / "run.json").exists()


def test_image_write_failure_closes_reader(runtime, monkeypatch):
    monkeypatch.setattr(demo.cv2, "imwrite", lambda *args: False)

    with pytest.raises(SystemExit) as error:
        demo.main(options(runtime))

    assert error.value.code == 1
    assert runtime["events"] == ["opened", "closed"]
    assert not (runtime["output"] / "run.json").exists()


def test_unavailable_detector_does_not_open_video(runtime):
    runtime["loader"].side_effect = RuntimeError(
        "Optional detector dependencies are unavailable."
    )

    with pytest.raises(SystemExit) as error:
        demo.main(options(runtime))

    assert error.value.code == 1
    assert runtime["events"] == []
    assert not runtime["output"].exists()


@pytest.mark.parametrize(
    "changes",
    [
        {"score": True},
        {"score": float("nan")},
        {"score": 1.1},
        {"box_xyxy_original_px": [1, 1, 1, 5]},
        {"box_xyxy_original_px": [-1, 0, 5, 5]},
        {"box_xyxy_original_px": [0, 0, 9, 5]},
        {"box_xyxy_original_px": [0, 0, float("inf"), 5]},
    ],
)
def test_invalid_predictions_never_publish_success(runtime, changes):
    prediction = {
        "label": "person",
        "score": 0.9,
        "box_xyxy_original_px": [1, 1, 5, 5],
    }
    prediction.update(changes)
    runtime["predict"].return_value = [prediction]

    with pytest.raises(SystemExit) as error:
        demo.main(options(runtime))

    assert error.value.code == 1
    assert runtime["events"] == ["opened", "closed"]
    assert not (runtime["output"] / "run.json").exists()

def test_default_mode_keeps_exact_baseline_frame_schema(runtime):
    runtime["predict"].return_value = [
        {"label": "truck", "score": 0.99, "box_xyxy_original_px": [0, 0, 8, 8]},
        {"label": "car", "score": 0.4, "box_xyxy_original_px": [1, 1, 6, 6]},
        {"label": "person", "score": 0.9, "box_xyxy_original_px": [2, 1, 5, 7]},
    ]
    demo.main(options(runtime, frames=("0",)))
    record = json.loads((runtime["output"] / "frame_000000.json").read_text())
    assert record == {
        "frame_index": 0, "original_width": 8, "original_height": 8,
        "score_threshold": 0.4,
        "detections": [
            {"id": 1, "label": "car", "score": 0.4,
             "box_xyxy_original_px": [1, 1, 6, 6]},
            {"id": 2, "label": "person", "score": 0.9,
             "box_xyxy_original_px": [2, 1, 5, 7]},
        ],
        "distance_verified": False, "safe_path_verified": False,
    }
    run = json.loads((runtime["output"] / "run.json").read_text())
    assert run["selected_classes"] == ["car", "person"]
    assert "candidate_mode" not in run


def test_explicit_default_mode_matches_implicit_default(runtime):
    demo.main(options(runtime, frames=("0",)))
    original = (runtime["output"] / "frame_000000.json").read_bytes()
    runtime["output"] = runtime["output"].parent / "explicit-default"
    demo.main(options(runtime, frames=("0",)) + ["--candidate-mode", "person-car"])
    assert (runtime["output"] / "frame_000000.json").read_bytes() == original


def test_vehicle_mode_keeps_raw_labels_and_records_grouping(runtime, capsys):
    labels = ["person", "car", "truck", "bus", "motorcycle", "bicycle"]
    runtime["predict"].return_value = [
        {"label": label, "score": 0.4,
         "box_xyxy_original_px": [1, 1, 6, 7]}
        for label in labels
    ] + [
        {"label": "dog", "score": 0.99, "box_xyxy_original_px": [0, 0, 8, 8]},
        {"label": "truck", "score": 0.39, "box_xyxy_original_px": [0, 0, 8, 8]},
    ]
    before = json.dumps(runtime["predict"].return_value, sort_keys=True)
    demo.main(options(runtime, frames=("0",)) + ["--candidate-mode", "person-vehicle"])
    record = json.loads((runtime["output"] / "frame_000000.json").read_text())
    detections = record["detections"]
    assert [d["label"] for d in detections] == labels
    assert [d["id"] for d in detections] == list(range(1, 7))
    assert [d["candidate_group"] for d in detections] == ["person"] + ["vehicle"] * 5
    assert all(d["score"] == 0.4 for d in detections)
    assert record["candidate_mode"] == "person-vehicle"
    mapping = {label: "vehicle" for label in labels if label != "person"}
    mapping["person"] = "person"
    assert record["candidate_group_mapping"] == mapping
    assert record["distance_verified"] is False
    assert record["safe_path_verified"] is False
    run = json.loads((runtime["output"] / "run.json").read_text())
    assert run["candidate_mode"] == "person-vehicle"
    assert run["selected_classes"] == sorted(labels)
    assert run["candidate_group_mapping"] == mapping
    assert run["status"] == "completed"
    assert "person=1, vehicle=5" in capsys.readouterr().out
    assert json.dumps(runtime["predict"].return_value, sort_keys=True) == before
    assert not runtime["frames"][0].any()


def test_invalid_candidate_mode_fails_before_loading(runtime):
    with pytest.raises(SystemExit) as error:
        demo.main(options(runtime) + ["--candidate-mode", "all"])
    assert error.value.code == 2
    runtime["loader"].assert_not_called()
    assert not runtime["output"].exists()


def test_vehicle_mode_empty_output_retains_experiment_identity(runtime):
    runtime["predict"].return_value = []
    demo.main(options(runtime, frames=("0",)) + ["--candidate-mode", "person-vehicle"])
    record = json.loads((runtime["output"] / "frame_000000.json").read_text())
    assert record["detections"] == []
    assert record["candidate_mode"] == "person-vehicle"
    assert record["candidate_group_mapping"]["truck"] == "vehicle"
    assert (runtime["output"] / "run.json").is_file()


def test_overlapping_classes_remain_distinct_candidates(runtime):
    runtime["predict"].return_value = [
        {"label": label, "score": score, "box_xyxy_original_px": [1, 1, 6, 6]}
        for label, score in (("truck", 0.9), ("car", 0.8))
    ]
    demo.main(options(runtime, frames=("0",)) + ["--candidate-mode", "person-vehicle"])
    rows = json.loads((runtime["output"] / "frame_000000.json").read_text())["detections"]
    assert len(rows) == 2
    assert [r["label"] for r in rows] == ["truck", "car"]
    assert all(r["candidate_group"] == "vehicle" for r in rows)


@pytest.mark.parametrize("label", ["truck", "bus", "motorcycle", "bicycle"])
def test_vehicle_labels_still_require_valid_boxes(runtime, label):
    runtime["predict"].return_value = [
        {"label": label, "score": 0.9, "box_xyxy_original_px": [0, 0, 9, 8]},
    ]
    with pytest.raises(SystemExit) as error:
        demo.main(options(runtime) + ["--candidate-mode", "person-vehicle"])
    assert error.value.code == 1
    assert runtime["events"] == ["opened", "closed"]
    assert not (runtime["output"] / "run.json").exists()


def test_vehicle_mode_does_not_change_failure_cleanup(runtime):
    runtime["predict"].side_effect = RuntimeError("Detector failed.")
    with pytest.raises(SystemExit) as error:
        demo.main(options(runtime) + ["--candidate-mode", "person-vehicle"])
    assert error.value.code == 1
    assert runtime["events"] == ["opened", "closed"]
    assert not (runtime["output"] / "run.json").exists()


def test_vehicle_mode_does_not_overwrite_existing_output(runtime):
    runtime["output"].mkdir()
    marker = runtime["output"] / "keep.txt"
    marker.write_text("existing result")
    with pytest.raises(SystemExit) as error:
        demo.main(options(runtime) + ["--candidate-mode", "person-vehicle"])
    assert error.value.code == 2
    assert marker.read_text() == "existing result"
    runtime["loader"].assert_not_called()


@pytest.fixture
def timed_runtime(runtime, monkeypatch):
    from perception.offline_video_source import DecodedVideoFrame

    delivered = [
        DecodedVideoFrame(pixels=frame, received_at=10.0 + 2 * index)
        for index, frame in enumerate(runtime["frames"])
    ]

    @contextmanager
    def reader(path):
        assert path == runtime["video"]
        runtime["events"].append("timed-opened")
        try:
            yield iter(delivered)
        finally:
            runtime["events"].append("timed-closed")

    monkeypatch.setattr(demo, "open_timestamped_video_frames", reader)
    runtime["delivered"] = delivered
    return runtime


def set_timing_clock(monkeypatch, values):
    from types import SimpleNamespace

    sequence = iter(values)
    monkeypatch.setattr(demo, "time", SimpleNamespace(monotonic=lambda: next(sequence)))


def test_timing_preserves_receipt_and_reports_stale_after_output(timed_runtime, monkeypatch):
    set_timing_clock(monkeypatch, [9.0, 10.2, 10.7, 10.8, 11.1, 11.2])
    demo.main(options(timed_runtime, frames=("0",)) + [
        "--record-timing", "--max-local-age-s", "1.0",
    ])
    output = timed_runtime["output"]
    report = json.loads((output / "timing.json").read_text())
    row = report["frames"][0]
    assert row["local_received_at"] == 10.0
    assert timed_runtime["delivered"][0].received_at == 10.0
    assert row["detector_call_elapsed_s"] == pytest.approx(0.5)
    assert row["candidate_filter_elapsed_s"] == pytest.approx(0.1)
    assert row["render_and_write_elapsed_s"] == pytest.approx(0.3)
    assert row["local_frame_age_at_candidates_ready_s"] == pytest.approx(0.8)
    assert row["local_frame_age_at_output_s"] == pytest.approx(1.1)
    assert row["local_status_at_candidates_ready"] == "available"
    assert row["local_status_at_output"] == "stale"
    assert row["source_capture_age_verified"] is False
    assert report["warmup_calls"] == 0
    assert report["decoded_frame_count"] == report["selected_frame_count"] == 1
    assert report["video_iteration_elapsed_s"] == pytest.approx(2.2)
    # A stale diagnostic status does not silently drop the saved candidates.
    frame = json.loads((output / row["frame_file"]).read_text())
    assert len(frame["detections"]) == 1
    assert "local_received_at" not in frame
    run = json.loads((output / "run.json").read_text())
    assert run["timing"] == {
        "file": "timing.json", "max_local_age_s": 1.0,
        "source_capture_age_verified": False,
    }
    assert timed_runtime["events"] == ["timed-opened", "timed-closed"]


def test_timing_without_budget_does_not_invent_freshness(timed_runtime, monkeypatch):
    set_timing_clock(monkeypatch, [9.0, 10.2, 10.7, 10.8, 11.1, 11.2])
    demo.main(options(timed_runtime, frames=("0",)) + ["--record-timing"])
    row = json.loads((timed_runtime["output"] / "timing.json").read_text())["frames"][0]
    assert row["local_freshness_assessed"] is False
    assert row["max_local_age_s"] is None
    assert row["local_status_at_candidates_ready"] is None
    assert row["local_status_at_output"] is None


def test_timing_records_only_selected_frames_and_keeps_vehicle_groups(timed_runtime, monkeypatch):
    set_timing_clock(monkeypatch, [
        9.0, 10.2, 10.7, 10.8, 11.1,
        14.2, 14.7, 14.8, 15.1, 15.2,
    ])
    demo.main(options(timed_runtime) + [
        "--record-timing", "--candidate-mode", "person-vehicle",
    ])
    output = timed_runtime["output"]
    timing = json.loads((output / "timing.json").read_text())
    assert [r["frame_index"] for r in timing["frames"]] == [0, 2]
    assert [r["local_received_at"] for r in timing["frames"]] == [10.0, 14.0]
    assert timing["decoded_frame_count"] == 3
    assert timing["selected_frame_count"] == 2
    assert timing["detector_call_median_s"] == pytest.approx(0.5)
    assert timed_runtime["predict"].call_count == 2
    frame = json.loads((output / "frame_000002.json").read_text())
    assert frame["candidate_mode"] == "person-vehicle"
    assert frame["detections"][1]["label"] == "bus"
    assert frame["detections"][1]["candidate_group"] == "vehicle"


def test_disabled_timing_uses_original_reader_and_no_clock(runtime, monkeypatch):
    from types import SimpleNamespace

    clock = Mock(side_effect=AssertionError("Timing must stay opt-in"))
    timestamped = Mock(side_effect=AssertionError("Unexpected timestamped reader"))
    monkeypatch.setattr(demo, "time", SimpleNamespace(monotonic=clock))
    monkeypatch.setattr(demo, "open_timestamped_video_frames", timestamped)
    demo.main(options(runtime, frames=("0",)))
    clock.assert_not_called()
    timestamped.assert_not_called()
    assert not (runtime["output"] / "timing.json").exists()
    run = json.loads((runtime["output"] / "run.json").read_text())
    assert "timing" not in run
    assert runtime["events"] == ["opened", "closed"]


def test_age_budget_without_timing_fails_before_loading(runtime):
    with pytest.raises(SystemExit) as error:
        demo.main(options(runtime) + ["--max-local-age-s", "1.0"])
    assert error.value.code == 2
    runtime["loader"].assert_not_called()
    assert not runtime["output"].exists()


@pytest.mark.parametrize("age", ["0", "-1", "nan", "inf", "True"])
def test_invalid_timing_budget_fails_before_loading(runtime, age):
    with pytest.raises(SystemExit) as error:
        demo.main(options(runtime) + ["--record-timing", "--max-local-age-s", age])
    assert error.value.code == 2
    runtime["loader"].assert_not_called()
    assert not runtime["output"].exists()


def test_timing_exact_age_boundary_uses_existing_classifier(timed_runtime):
    delivered = timed_runtime["delivered"][0]
    row = demo._frame_timing(0, delivered, 10.0, 10.5, 11.0, 11.0, 1.0)
    assert row["local_status_at_candidates_ready"] == "available"
    assert row["local_status_at_output"] == "available"
    row = demo._frame_timing(0, delivered, 10.0, 10.5, 11.0, 11.0001, 1.0)
    assert row["local_status_at_output"] == "stale"


@pytest.mark.parametrize("stamps", [
    (9.9, 10.5, 10.6, 10.7),
    (10.1, 10.0, 10.6, 10.7),
    (10.1, 10.5, 10.4, 10.7),
    (10.1, 10.5, 10.6, 10.5),
    (float("nan"), 10.5, 10.6, 10.7),
    (10.1, float("inf"), 10.6, 10.7),
    (True, 10.5, 10.6, 10.7),
    (10**1000, 10**1000, 10**1000, 10**1000),
])
def test_invalid_timing_stamps_are_rejected(timed_runtime, stamps):
    with pytest.raises(ValueError, match="nondecreasing"):
        demo._frame_timing(0, timed_runtime["delivered"][0], *stamps, None)


def test_timing_clock_regression_closes_reader_without_success(timed_runtime, monkeypatch):
    set_timing_clock(monkeypatch, [9.0, 10.2, 10.1, 10.8, 11.1])
    with pytest.raises(SystemExit) as error:
        demo.main(options(timed_runtime, frames=("0",)) + ["--record-timing"])
    assert error.value.code == 1
    assert timed_runtime["events"] == ["timed-opened", "timed-closed"]
    assert not (timed_runtime["output"] / "run.json").exists()
    assert not (timed_runtime["output"] / "timing.json").exists()


def test_missing_timed_frame_never_publishes_completed_run(timed_runtime, monkeypatch):
    set_timing_clock(monkeypatch, [9.0, 10.2, 10.7, 10.8, 11.1, 15.0])
    with pytest.raises(SystemExit) as error:
        demo.main(options(timed_runtime, frames=("0", "5")) + ["--record-timing"])
    assert error.value.code == 1
    assert timed_runtime["events"] == ["timed-opened", "timed-closed"]
    assert not (timed_runtime["output"] / "run.json").exists()
    assert not (timed_runtime["output"] / "timing.json").exists()


def test_timing_report_write_failure_never_publishes_success(timed_runtime, monkeypatch):
    set_timing_clock(monkeypatch, [9.0, 10.2, 10.7, 10.8, 11.1, 11.2])
    writer = demo._write_json

    def fail_timing(path, value):
        if path.name == "timing.json":
            raise OSError("Cannot write timing report")
        writer(path, value)

    monkeypatch.setattr(demo, "_write_json", fail_timing)
    with pytest.raises(SystemExit) as error:
        demo.main(options(timed_runtime, frames=("0",)) + ["--record-timing"])
    assert error.value.code == 1
    assert timed_runtime["events"] == ["timed-opened", "timed-closed"]
    assert not (timed_runtime["output"] / "run.json").exists()


def test_iteration_timing_failure_never_publishes_success(timed_runtime, monkeypatch):
    set_timing_clock(monkeypatch, [9.0, 10.2, 10.7, 10.8, 11.1, 11.0])
    with pytest.raises(SystemExit) as error:
        demo.main(options(timed_runtime, frames=("0",)) + ["--record-timing"])
    assert error.value.code == 1
    assert not (timed_runtime["output"] / "run.json").exists()
    assert not (timed_runtime["output"] / "timing.json").exists()
