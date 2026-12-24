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