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

## Run the offline demo

From the repository root, run:

```bash
python3 -m simulation.demo_camera_frame_status
```

The demo creates a temporary two-pixel image and checks the same frame
twice. It prints `available` immediately, `stale` after about 2.1 seconds,
and `missing` for a separate case where no frame was received.

No camera or extra Python packages are required. The temporary image is
removed when the demo finishes.

To use your own image, pass its path:

```bash
python3 -m simulation.demo_camera_frame_status "/path/to/image.png"
```

The demo reads the file as bytes without decoding the image. If the file
cannot be read, it prints an error and exits with status `1`.

To validate a plain P3 PPM image before checking frame age, run:

```bash
python3 -m simulation.demo_camera_frame_status --validate-ppm /path/to/image.ppm
```

This option supports plain RGB P3 PPM images with a maximum color value
of 255 and no comments. Invalid input prints an error and exits with
status `1`. Without this option, the demo reads the file as bytes.