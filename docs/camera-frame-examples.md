# Camera frame examples

These examples use synthetic images and a simulated clock.
The two-second limit is a test value, not a project requirement.

| Scenario | Received at | Checked at | Expected status |
| --- | --- | --- | --- |
| A frame arrived recently | 10.0 s | 11.0 s | `available` |
| A frame arrived exactly two seconds ago | 10.0 s | 12.0 s | `available` |
| The last frame arrived more than two seconds ago | 10.0 s | 12.1 s | `stale` |
| No frame has arrived | — | 12.0 s | `missing` |
| The frame appears to have arrived after the check | 13.0 s | 12.0 s | Raises `ValueError` |

Receipt time and check time must use the same clock. If the receipt time
is later than the check time, the frame age is negative and the input is rejected.

Receipt time tells us when the application got the frame. It does not
tell us when the camera captured it. Unknown capture time stays unknown.

`available` means the image can be passed to an image processor.
Neither `stale` nor `missing` provides evidence that the scene is clear.
