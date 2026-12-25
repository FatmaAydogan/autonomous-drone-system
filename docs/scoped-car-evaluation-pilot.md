# Scoped car-evaluation pilot and next evaluation plan

Status: exploratory development pilot; reference-class review incomplete.

## Fixed pilot setup

Source: `19714341-uhd_3840_2160_30fps.mp4`.
Frames: 300, 600 and 1050, from the same previously used development video.
Original dimensions: 2560 x 1440.
Fixed region in original-image xyxy pixels: [1300, 800, 2200, 1050].
The frame indices and region were recorded before inspecting these selected
frames. Each frame received one draft car reference before its new model
predictions were inspected.

Predictions used Faster R-CNN ResNet50-FPN V2 with local COCO_V1 weights on
CPU and score >= 0.40. Matching used same-class, score-ordered greedy,
one-to-one IoU >= 0.50. Only predicted car boxes fully contained in the
fixed region were included; outside and boundary-crossing boxes were
excluded without clipping.

## Draft comparison

| Frame | Draft references | Retained car predictions inside region | Matches | Matched IoU |
| --- | --- | --- | --- | --- |
| 300 | 1 | 0 | 0 | — |
| 600 | 1 | 1 | 1 | 0.928 |
| 1050 | 1 | 1 | 1 | 0.882 |

Two of three draft references matched. Reference geometry and thresholds
were not changed after inspecting these prediction results.

## Annotation issue and disposition

The frame-300 target is a high-roof, van-like vehicle partly occluded by
fixed roadside equipment. Its assignment to the selected passenger-car/SUV
class is unresolved from the reviewed imagery. The initial car label was
premature and remains a draft, rather than verified ground truth.

No retained car prediction inside the region is established for frame 300
at the configured threshold. This alone does not establish a missed car:
its reference class is unresolved, and below-threshold predictions and
other model classes are outside the saved inspection output.

Preserve all three preselected frames, draft references and the 2/3 draft
matching result. Do not remove frame 300 retrospectively to present the
two remaining matches as perfect performance.

Regional reference completeness has not been verified. No precision,
recall, F1 or mAP is reported. This small, same-video pilot is not an
independent test of generalization, an obstacle-coverage evaluation or a
flight-safety assessment.

Original images, selection plan, references and matching output remain
outside Git. The comparison report is `scoped_car_draft_comparison.json`.

## Next evaluation package

Use a different user-provided local clip, approximately 10–20 seconds,
with a few clearly visible passenger cars or SUVs. Prefer a scene without
ambiguous vans or trucks so class-definition review is manageable.
This is a new development sample unless held out under a separate protocol;
pretrained-model training-set independence is not established.

1. Inspect the source without prediction overlays, record its identity and
   dimensions, and select three frame indices before inference.
2. Evaluate the full selected frames for the car class. Record all visible
   selected-class objects, including partially visible ones according to
   the written visible-extent policy. Do not omit difficult examples.
3. Record ambiguous classes and extent decisions explicitly. Resolve them
   before treating references as complete; otherwise retain partial status
   and withhold precision/recall.
4. Review annotations without model boxes, preserve the drafts, and freeze
   the reviewed reference files before opening model predictions.
5. Run the fixed existing model at score 0.40; match at IoU 0.50. Do not tune
   settings on these results.
6. When full selected-class annotation completeness is verified for the
   evaluated frames, report TP, FP and FN, precision and recall. Explicitly
   handle zero denominators as undefined rather than inventing a value.
7. Include per-frame error review and sample size. Do not equate software
   tests or a small evaluation result with deployment readiness.

Keep the pilot report and this plan together in the next documentation
change. Avoid a separate commit for each annotation adjustment.
