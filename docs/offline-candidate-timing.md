# Optional offline candidate timing

Status: local processing measurements; no flight authority or live-camera
capture-age verification.

## Enable

The existing CLI, selected-frame options and person/car default remain
unchanged. Add `--record-timing` to either candidate mode to create a
separate `timing.json` alongside the existing per-frame files. Its filename
is recorded in `run.json` only when timing is enabled.

Example from the repository root:

```bash
~/.venvs/drone-obstacle-review/bin/python -m simulation.check_offline_objects \
  "$HOME/drone/obstacle-experiments/input/6010488-uhd_3840_2160_25fps.mp4" \
  --weights "$HOME/.cache/torch/hub/checkpoints/fasterrcnn_resnet50_fpn_v2_coco-dd69338a.pth" \
  --output "$HOME/drone/obstacle-experiments/third-video/timed-vehicle-results" \
  --frames 50 200 350 \
  --score-threshold 0.40 \
  --candidate-mode person-vehicle \
  --record-timing
```

Use a new output directory. Model loading and class grouping retain their
existing behavior. Weights remain local; no model downloads are added.

## What is measured

The timestamped reader records `time.monotonic()` after decoding each
frame locally. The CLI keeps that original receipt timestamp throughout
processing; it never resets receipt time when predictions become ready.

Each selected-frame timing record contains:

| Field | Meaning |
| --- | --- |
| local_received_at | Original local decoded-frame delivery time |
| receipt_to_inference_start_s | Time from delivery until detector call starts |
| detector_call_elapsed_s | Transforms, model call and raw output conversion |
| candidate_filter_elapsed_s | Python candidate validation, filtering and grouping |
| render_and_write_elapsed_s | Drawing plus annotated JPEG and per-frame JSON writes |
| selected_frame_processing_elapsed_s | Detector-call start through per-frame output completion |
| local_frame_age_at_candidates_ready_s | Candidate-ready time minus original local receipt time |
| local_frame_age_at_output_s | Per-frame output completion minus original local receipt time |

Absolute timestamps share the current process's monotonic clock domain;
they are not UTC timestamps or comparable capture times across machines.

The detector-call median, minimum and maximum describe selected frames.
There are no warm-up calls, so the first call may include cold-start effects.
`video_iteration_elapsed_s` includes reader open/close, decoding selected
and skipped frames, selected processing and per-frame outputs. It excludes
model loading and the final timing/run report writes. The input is decoded
as fast as the loop permits, without playback pacing.

These observations are not live-video FPS, a deployment performance
guarantee or elapsed time since camera capture. File seeking/decoding,
transport buffering and sensor exposure age are not established by a
post-decoding local receipt timestamp.

## Optional local-age observations

Timing alone does not choose a freshness budget. Its status fields are
null and `local_freshness_assessed` is false unless an explicit budget is
provided with `--max-local-age-s`.

For a separate diagnostic, add for example `--max-local-age-s 1.0` together
with `--record-timing`. The example is a local diagnostic budget, not a
validated flight-control requirement. Nonpositive or nonfinite budgets
are rejected, as is a budget without `--record-timing`.

The existing `DecodedVideoFrame.status` / `classify_frame_receipt` contract
is reused at candidate-ready and output-completed times. Equality at the
age limit remains available; greater age is stale. A frame may therefore
be available when candidates are ready and stale after drawing/writing.
Both observations use the original receipt timestamp.

These statuses do not suppress candidates, authorize navigation or assert
sensor/source freshness. `source_capture_age_verified` remains false.
A saved local status describes its recorded check instant, not any later
consumer's current view.

## Compatibility and failure behavior

Without `--record-timing`, the original reader is used, no timing clock
is sampled by the CLI, and frame/run output schemas are unchanged.
With timing enabled, frame JSONs and previews also retain their existing
candidate schemas; timing data resides in its separate report.

Existing output-directory protection and context-managed reader cleanup
are preserved. Missing requested frames, invalid timing, or timing-report
write failures do not publish a completed `run.json`. Partial frame files
may remain, as with other CLI failures.

The reader and frame-status modules are used without modification.

## Preparation validation and remaining checks

In the preparation workspace, 106 targeted tests passed across the CLI,
video reader and frame-status tests. The provided source and tests were
used, with a test-only stand-in for the numeric finite-number helper that
was absent from the source package. That stand-in is not delivered or
installed. The complete project suite must run with its actual helper.

A real-video reader/I/O smoke check replayed the supplied saved detector
outputs on frames 50, 200 and 350. It decoded 351 frames and processed
three. Per-frame JSON/JPEG bytes matched the prior vehicle CLI with timing
both disabled and enabled. This verifies compatibility and plumbing; its
cached-prediction durations are not real inference measurements.

Fresh model inference, real timings and the complete repository suite
remain to be checked in the user's Mac environment.

## Local model measurement

The full local suite passed: 2665 tests and 139 subtests.

Fresh CPU inference processed third-video frames 50, 200 and 350
using person-vehicle mode, score threshold 0.40 and --record-timing.
Each frame retained 13 vehicle candidates. No warm-up calls were made.

| Frame | Detector call | Render/write | Local frame age at output |
| --- | --- | --- | --- |
| 50 | 1.827 s | 69.1 ms | 1.896 s |
| 200 | 1.445 s | 24.6 ms | 1.470 s |
| 350 | 1.464 s | 25.7 ms | 1.490 s |

The detector-call median was 1.464 s. Detector calls accounted for
approximately 97.5% of selected-frame processing time.
Candidate filtering took less than 0.12 ms per frame.

No local-age budget was supplied, so freshness statuses remained null.
These three local measurements do not establish live-video FPS,
camera capture age or deployment readiness.

The generated timing report remains outside Git.