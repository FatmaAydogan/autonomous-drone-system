# Offline object detection baseline

Status: exploratory development experiment; not integrated into navigation.

## Input and scope

Video: `13603178_2160_3840_30fps.mp4`
Decoded frame size: 2160 x 3840.
Development frames: 0, 120 and 240 from the same video.

Selected classes: person and car.
Displayed score threshold: 0.40.
Model scores are not calibrated probabilities of correctness.

The video, weights and generated outputs are stored outside the repository.

## Compared models

- TorchVision SSDLite320 MobileNetV3 Large, COCO_V1 weights.
- TorchVision Faster R-CNN ResNet50-FPN V2, COCO_V1 weights.

Both models processed the same full frames on CPU using their respective
standard preprocessing. Architecture and internal resizing differ.

| Frame | SSDlite person/car predictions | Faster R-CNN person/car predictions |
| --- | --- | --- |
| 0 | 0 / 2 | 7 / 6 |
| 120 | 0 / 1 | 8 / 6 |
| 240 | 0 / 1 | 7 / 6 |

These are prediction counts, not verified object counts.

Visual inspection found that Faster R-CNN detected several pedestrians and
cars missed by SSDlite. A person prediction over a red umbrella region in
frame 120 appeared to be a false positive. Ambiguous predictions remain
unresolved. No exhaustive ground-truth annotation or precision/recall
measurement has been completed.

An additional upper-half crop experiment with SSDlite retained no person
or car predictions at the same 0.40 threshold.

## CPU timing

Environment: Apple Silicon arm64, Python 3.10.18, PyTorch 2.8.0,
TorchVision 0.23.0.

Each model received one warm-up call, followed by three repetitions over
the three frames: nine timed calls per model.

Timing includes the weights transform and model call. Image loading,
model loading, drawing and output writing are excluded.

| Model | Median | Minimum | Maximum |
| --- | --- | --- | --- |
| SSDlite | 0.191 s | 0.182 s | 0.198 s |
| Faster R-CNN | 1.576 s | 1.548 s | 1.694 s |

This small local measurement is not end-to-end video FPS or a deployment
performance guarantee.

## Development decision

Retain Faster R-CNN as an offline development candidate.
Do not connect either model to flight decisions based on these results.

Next steps:
- Complete explicit annotation and error review.
- Evaluate on a different video without tuning against its results.
- Assess acceleration separately if needed.

No distance, collision risk, safe-path or general obstacle-coverage
claims are established.
## Separate-scene evaluation

Source:
https://www.pexels.com/video/a-city-street-with-people-walking-and-cars-driving-19714341/

Local filename: `19714341-uhd_3840_2160_30fps.mp4`.
Actual decoded size: 2560 x 1440, approximately 29.97 FPS.

Frames 0, 450 and 900 were selected before viewing model predictions.
Unannotated frames were reviewed to establish selected visual checkpoints.

The configuration remained fixed:
- Faster R-CNN ResNet50-FPN V2, COCO_V1 weights.
- CPU execution and standard model preprocessing.
- Full-frame input.
- Person and car classes.
- Score threshold: 0.40.

| Frame | Person predictions | Car predictions |
| --- | --- | --- |
| 0 | 39 | 6 |
| 450 | 30 | 8 |
| 900 | 25 | 10 |

These are prediction counts, not verified object counts.

Visual review found boxes on several preselected checkpoints, including
the white SUV and distinct foreground pedestrians in frames 0 and 450,
and the crossing white car and left-side pedestrian group in frame 900.

Crowded and partially occluded regions remain unresolved. Some overlapping
boxes are possible duplicate detections; overlap alone does not establish
duplication. No exhaustive annotations, one-to-one matching or
precision/recall measurements have been completed.

The results support continued offline development with this candidate.
They do not establish generalization accuracy, source-training independence,
distance, collision risk, safe paths or suitability for flight control.

No model settings were adjusted using this scene's prediction results.
## Reusable offline inspection CLI

`simulation/check_offline_objects.py` reuses the existing context-managed
video reader and processes explicitly selected frame indices.

Torch and TorchVision are optional dependencies imported only when loading
the detector. The tool loads an explicitly supplied local state dictionary
with `weights_only=True`; it does not download weights.

Example, using the separate detector environment:

```bash
"$HOME/.venvs/drone-obstacle-review/bin/python" \
  -m simulation.check_offline_objects \
  "$HOME/drone/obstacle-experiments/input/19714341-uhd_3840_2160_30fps.mp4" \
  --weights "$HOME/.cache/torch/hub/checkpoints/fasterrcnn_resnet50_fpn_v2_coco-dd69338a.pth" \
  --output "$HOME/drone/obstacle-experiments/second-video/new-cli-run" \
  --frames 0 450 900 \
  --score-threshold 0.40
```

The output directory must not already exist. Each selected frame produces
an annotated JPEG and JSON predictions in original pixel coordinates.
A successful run writes `run.json` with configuration and package versions.

Failures may leave partial output. Requested frames that are not delivered
produce an error rather than a completed-run manifest. The underlying
reader does not distinguish every decode failure from end of stream.

The weights label records the intended COCO_V1 configuration; it does not
independently authenticate the supplied checkpoint's origin.

On the second video, the CLI exited with status 0. Predictions for frames
0, 450 and 900 exactly matched the earlier experiment in the same environment.

Tests use a fake detector without Torch imports, model downloads or live
transport. The local full suite passed with 2620 tests and 127 subtests.

This remains an offline object-candidate inspection tool, not a distance,
collision-risk or flight-control component.

## Partial manual car-reference matching

For frame 450 of the second video, manual annotation drafts were reviewed:
- One duplicate reference was removed.
- One obscured vehicle was retained separately as uncertain.
- One bus was excluded from the selected car class.
- Seven car references remained; full-frame completeness was not verified.

Matching used the existing predictions at score >= 0.40 and same-class
IoU >= 0.50. Predictions were processed in descending score order, with
each prediction and reference used at most once.

All seven selected references matched distinct predictions.
Matched IoUs ranged from 0.618 to 0.878.
Prediction ID 38 had no match in this partial reference set.

This is a selected-reference matching result, not full-frame accuracy,
precision, recall or mAP. Unmatched predictions require individual review because the
annotations are incomplete. Follow-up findings are recorded below.

Annotation files and matching outputs remain outside the repository.

### Follow-up review of unmatched prediction 38

The initially unmatched car prediction 38 was inspected in an enlarged
contextual crop. It covers apparent pole-mounted fixed equipment rather
than an automobile and was manually classified as a false-positive car
prediction. The exact equipment type was not verified.

This finding does not change the seven one-to-one reference matches.
Other uncertain regions and full-frame annotation completeness remain
unresolved. No full-frame precision, recall or mAP is reported.

## Partial manual person-reference matching

For frame 450 of the second video, eleven selected person references
in the lower-left region were compared with the existing predictions.

Four misplaced reference boxes were manually corrected using the
original-resolution frame. Seven other boxes were retained unchanged.
Eleven deferred annotations remain outside this comparison.

Matching used person predictions at score >= 0.40 and IoU >= 0.50.
Predictions were processed in descending score order, selecting the
highest-IoU available reference. Each prediction and reference was
used at most once.

All eleven selected references matched distinct predictions.
Matched IoUs ranged from 0.594 to 0.957.
No selected reference remained unmatched.

This is a partial selected-reference result. Regional and full-frame
annotation completeness remain unverified. No full-frame precision,
recall or mAP is reported. Predictions outside these matches are not
classified as false positives.

The corrected annotations, review image and matching report remain
outside the repository.

## Partial lower-right person-reference matching

For frame 450 of the second video, ten selected person references
in the lower-right review crop were compared with existing predictions.
The previously deferred person_LL_003 reference was included once.
Two additional occluded-person regions remained unresolved and were
excluded from matching.

Manual review extended the R07 and R08 boxes to include visible
body fragments behind the railing. Hidden body parts were not inferred.

Using the same score >= 0.40 and one-to-one IoU >= 0.50 matching
procedure, nine of ten selected draft references matched predictions.
R08 remained unmatched.

Prediction 27 was the only retained person prediction overlapping R08.
Its IoU was 0.494 with R08 and 0.683 with R07; it was assigned to R07.
Thresholds were unchanged.

R08 remains an unmatched draft reference, pending further annotation
review. This is not a definitive missed-detection classification.

Regional and full-frame annotation completeness remain unverified.
No full-frame precision, recall or mAP is reported.
Annotations, review images and matching reports remain outside Git.

## Reusable partial-reference matcher

The CLI `simulation.match_offline_objects` compares saved person/car
predictions with manual references without loading a model.

It validates frame indices, image dimensions, IDs, scores and boxes.
Matching uses descending prediction score and the highest-IoU available
same-class reference, with each prediction and reference used once.
Equal scores and IoUs preserve input order.

Only the reference objects list is compared. Deferred annotations and
uncertain regions are excluded. Existing output files are not overwritten.

Example:
python -m simulation.match_offline_objects REFERENCES.json PREDICTIONS.json --output NEW_REPORT.json

Defaults are score >= 0.40 and IoU >= 0.50.

Local CLI runs reproduced 11/11 lower-left matches and 9/10 lower-right
matches, with person_LR_008 unmatched. The full local suite passed:
2630 tests and 139 subtests.

Results remain partial-reference comparisons. No full-frame precision,
recall or mAP is calculated.

## Dense Scene Experiment

A separate offline evaluation was conducted on a dense
vehicle scene using the existing person-vehicle candidate mode.

Results and limitations are documented in
[Offline Dense Scene Evaluation](offline-dense-scene-evaluation.md).
