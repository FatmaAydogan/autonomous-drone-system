# Offline Dense Scene Evaluation

## Experimental Setup

- Source: Pexels video 2406463
- Resolution: 3840 x 2160
- FPS: 23.98
- Model: Faster R-CNN ResNet50 FPN V2
- Device: CPU
- Score threshold: 0.40
- Candidate mode: person-vehicle
- Selected frames: 48, 180, 312

## Results

| Frame | Person candidates | Vehicle candidates | Detector call (s) |
|---|---:|---:|---:|
| 48 | 1 | 30 | 1.933 |
| 180 | 5 | 7 | 1.606 |
| 312 | 2 | 3 | 1.924 |

Median detector call: 1.924 seconds.
Video iteration time: 7.595 seconds.

## Observations

Visual inspection indicates substantial detection omissions
in the dense scene. Candidate counts decrease across the
selected frames.

## Limitations

Reference annotations are incomplete. Candidate counts are
not verified object counts. Precision, recall and mAP are
therefore not reported.

Local processing measurements do not establish live-camera
latency, obstacle distance, collision risk or flight safety.

No flight integration or operational approval is implied.
