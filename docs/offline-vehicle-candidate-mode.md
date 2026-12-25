# Experimental offline person/vehicle candidate mode

Status: separate development experiment; no navigation or flight integration.

## Behavior

`simulation.check_offline_objects` keeps the existing `person-car` mode as
its default. Omitting `--candidate-mode`, or explicitly selecting
`--candidate-mode person-car`, retains the existing person/car filtering
and frame-output schema.

Opt in with `--candidate-mode person-vehicle` to retain person, car, truck,
bus, motorcycle and bicycle predictions at the chosen score threshold.
Each retained row keeps its original `label`, score and original-image
box. A separate `candidate_group` is `person` for person predictions and
`vehicle` for the five selected vehicle labels. The run and frame records
identify the experimental mode and grouping map.

For example, `label: truck` remains `truck`; it is not renamed to `car`.
The annotated preview displays both the original label and candidate group.
IDs are sequential within each frame and mode and need not agree between
modes. Compare original labels, scores and boxes when checking reproduction.

Grouping does not perform tracking or cross-class deduplication. Two
overlapping predictions with different labels remain two candidate rows,
even when both belong to the vehicle group. Printed vehicle counts are
candidate counts, not verified numbers of distinct vehicles.

## Run

Run from the repository root with the existing detector environment:

```bash
~/.venvs/drone-obstacle-review/bin/python -m simulation.check_offline_objects \
  "$HOME/drone/obstacle-experiments/input/6010488-uhd_3840_2160_25fps.mp4" \
  --weights "$HOME/.cache/torch/hub/checkpoints/fasterrcnn_resnet50_fpn_v2_coco-dd69338a.pth" \
  --output "$HOME/drone/obstacle-experiments/third-video/vehicle-mode-results" \
  --frames 50 200 350 \
  --score-threshold 0.40 \
  --candidate-mode person-vehicle
```

The output directory must be new. Model weights remain local; no model
or backbone weights are automatically downloaded. Both modes use the same
model inference and preprocessing; grouping occurs after inference.

## Evaluation boundaries

The earlier same-class car result remains 0/6 on the third-video draft
references. Grouping does not correct that result. This mode was motivated
by the already-inspected SUV/truck confusion and is therefore a post-hoc
development modification, not independently validated improvement.

Any group-level matching or accuracy evaluation requires a separately
specified reference taxonomy, scope, thresholds and overlap/duplicate
policy. The existing partial-reference matching CLI is unchanged and
supports its original person/car reference labels; experimental truck,
bus, motorcycle and bicycle rows are not valid inputs to that old contract.
Do not relabel or drop these rows to present a vehicle run as the car baseline.

This tool still provides no distance, collision risk, safe-path assessment,
source-age verification or flight authority. Model scores are not calibrated
probabilities of correctness.

## Validation

Targeted fake-detector tests cover the unchanged default frame schema,
explicit-default equivalence, inclusive score filtering, raw-label and group
preservation, selected classes, empty experimental runs, overlapping-class
candidates, invalid modes and boxes, cleanup and existing-output protection.
No Torch imports or weight downloads are needed by these tests.

In the preparation workspace, 34 targeted tests passed. A test-support copy
of the previously supplied video reader was used to satisfy imports; the
CLI tests replace the reader with their fake fixture. The complete project
suite and fresh model inference must also be checked in the user's project.

Replay of the supplied third-video all-class diagnostic reproduced the
saved baseline person/car rows exactly on frames 50, 200 and 350. Each replay
retained two truck-labeled vehicle candidates in the fixed ROI. This is a
saved-output replay, not fresh inference or a vehicle accuracy metric.
On frame 50, default-mode JSON and JPEG bytes also matched the original CLI
implementation under the same preparation environment.

## Local project validation

The full local suite passed: 2642 tests and 139 subtests.

Fresh CPU inference on third-video frames 50, 200 and 350 retained
13 vehicle candidates per frame. Their original labels, scores and
boxes matched the earlier all-class diagnostic exactly.

The six selected draft SUV appearances remained labeled truck and
were included in the vehicle group. The earlier 0/6 same-class car
matching result was preserved.

This verifies grouping behavior on an already inspected development
example, not independent vehicle-detection accuracy.