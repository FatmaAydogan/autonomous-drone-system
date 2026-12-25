# Offline object annotation policy

Status: manual annotation protocol for development evaluation.

## Selected classes

- person: a clearly identifiable human, including partially visible people.
- car: passenger cars and SUVs.
- Buses, trucks and ambiguous vehicle types are outside this selected scope.

## Bounding boxes

Use original-image pixel coordinates in xyxy format.

For a person, draw the smallest rectangle containing their clearly
attributable visible body parts and clothing, including visible hands
and feet.

Exclude separately identifiable bags, luggage and other carried objects.
If their boundaries cannot be distinguished reliably from the person,
flag the annotation for review rather than silently applying a different
rule.

Do not infer hidden body parts or extend boxes beyond the image.
For occluded objects, include visible fragments only when they can
confidently be assigned to the same object.

## Uncertainty

If the class, object identity or visible extent cannot be determined,
record an uncertain region with a reason.

An uncertain region may contain more than one person.
Do not treat the number of uncertain regions as an object count.

Do not adjust reference boxes to improve their overlap with predictions.

## Review procedure

Annotate the original image without model prediction overlays.
Use neighboring frames only to clarify identity or occlusion.
All box coordinates must describe the selected target frame.

Assign each object one stable ID. Overlapping review crops must not
produce duplicate references for the same object.

Keep drafts, revisions and unresolved regions identifiable.

## Evaluation scope

Current annotations are partial development references.
The inspected videos and frames are development material, not an
untouched test set.

Selected-reference matching uses score >= 0.40 and same-class,
one-to-one IoU >= 0.50.

Do not calculate full-frame precision, recall or mAP from incomplete
references. Unmatched predictions are not automatically false positives.
Unmatched draft references require individual review.

No distance, collision-risk or safe-path assessment is established.

## Existing development annotations

Earlier reference boxes were created before this policy was finalized.
They have not yet been verified against every rule in this document.

Previously reported matching results remain historical partial-reference
results for those exact annotation versions. Do not reinterpret them as
results from annotations verified under this policy.

Policy-driven corrections must preserve the previous files and record
the changed IDs and reasons. Review reference geometry without prediction
overlays before rerunning matching.

## Initial carried-object review

A targeted visual review identified four existing references requiring
review under the carried-object rule:

- person_LL_001: handbag beside the purple-clothed person.
- person_LL_005: backpack on the red-clothed person.
- person_LL_012: bags and luggage beside the information sign.
- person_LR_006: backpack and carried items near the railing.

This is a targeted review, not an exhaustive audit of all references.
No boxes or matching thresholds were changed during this inspection.
Existing matching results remain tied to the earlier annotation files.

## Initial policy review on frame 450

Two lower-left reference boxes were revised after visual inspection
without model prediction overlays:

- person_LL_001: reduced the right boundary beside the handbag.
- person_LL_012: included the visible head and shoes and reduced
  the boundary beside the suitcase.

The revised draft was saved separately, preserving earlier annotations.
The matching CLI retained 11/11 selected-reference matches at the
unchanged score and IoU thresholds.

person_LL_005 and person_LR_006 remain pending carried-object review.
This was a targeted review; the complete reference set has not been
verified against this policy.

Annotations, review images and matching outputs remain outside Git.

## Follow-up review of LL005

The person_LL_005 box was revised to include visible hair and shoes
and tighten the outer rectangle around the body and clothing.
Backpack pixels inside that rectangle were not removed by cutting
visible body parts.

The separate lower-left policy_v2 draft reproduced 11/11 matches
when run locally with the matching CLI and unchanged thresholds.

person_LR_006 remains unresolved because the carried item, hand and
clothing boundaries cannot be assigned confidently.
R08 remains unmatched in the earlier partial-reference comparison.

This targeted review does not certify the complete reference set
against the annotation policy. Previous files remain preserved.
