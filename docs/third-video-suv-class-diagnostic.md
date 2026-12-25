# Third-video SUV class diagnostic

Status: scoped development diagnostic against manual draft references.

## Setup and original result

`6010488-uhd_3840_2160_25fps.mp4`, 3840 x 2160, 25 FPS.
Frames 50, 200 and 350 (2, 8 and 14 seconds). Fixed region:
[0, 1100, 1400, 1850] in original-image pixels. The same two foreground
SUVs contribute six appearances; these are not six independent vehicles.

The fixed Faster R-CNN ResNet50-FPN V2 COCO_V1 CPU baseline produced
zero retained car predictions inside the region at score >= 0.40.
Same-class matching at IoU >= 0.50 therefore matched 0/6 draft references.
References, region and thresholds were preserved.

## Reproduction and all-class inspection

All-class inference reproduced the earlier person/car labels, scores and
boxes exactly on all three frames. The diagnostic used the same local
weights and preprocessing. Other classes at score >= 0.40 and model-returned
lower-score ROI candidates were recorded separately. The internal model
score threshold was 0.05. Raw logits/proposals were not inspected.

For diagnosis only, truck boxes were paired one-to-one with the frozen
SUV-as-car draft references, ignoring the class label and requiring
IoU >= 0.50. Every paired truck box was also fully inside the fixed region.

| Frame | Reference | Truck score | Diagnostic IoU |
| --- | --- | --- | --- |
| 50 | car_000050_001 | 0.886 | 0.930 |
| 50 | car_000050_002 | 0.888 | 0.909 |
| 200 | car_000200_001 | 0.913 | 0.937 |
| 200 | car_000200_002 | 0.932 | 0.910 |
| 350 | car_000350_001 | 0.802 | 0.931 |
| 350 | car_000350_002 | 0.939 | 0.867 |

All six overlapping retained predictions were labeled truck. Car candidates
overlapping these references were present below the fixed 0.40 threshold.
They were inspected diagnostically and were not promoted into the evaluation.

## Interpretation and disposition

Relative to the selected SUV-as-car convention, this is evidence of class
confusion on these two vehicles. The original finding was not simply an
absence of spatially overlapping retained detections. It remains 0/6
same-class draft car matches: diagnostic truck overlaps are not correct
car detections. Model labels do not determine reference ground truth.

The references remain manual drafts and regional completeness is not
independently verified. No precision, recall, F1 or mAP is reported.
This tiny correlated sample does not establish general performance or
a lighting-related cause.

Preserve the original predictions and this negative result. Do not relabel
all trucks as cars, change reference labels to follow the model, or lower
the evaluation threshold retrospectively to claim improved performance.

Before evaluating a modified model or class grouping, specify a separate
protocol and check it on other reviewed examples, retaining this sample
as an already-inspected development failure case.

Videos, weights, references and generated JSON outputs remain outside Git.
The diagnostic evidence is all_class_diagnostic.json; the derived review
is third_video_class_confusion_review.json.

No distance, collision-risk, general obstacle coverage or flight-safety
assessment is established.
