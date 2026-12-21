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

The demo first prints `missing` because no frame has been stored yet.
It then stores a frame and prints `available`. After about 2.1 seconds,
it checks the same frame again and prints `stale`.

No camera or extra Python packages are required. The temporary image is
removed when the demo finishes.

To use your own image, pass its path:

```bash
python3 -m simulation.demo_camera_frame_status "/path/to/image.png"
```

The demo reads the file as bytes without decoding the image. If the file
cannot be read, it prints an error and exits with status `1`.

The offline demo accepts files up to 5 MiB. If a file exceeds that
limit, the demo rejects it without reading the rest of the file.
Empty files are rejected even when PPM validation is disabled.

To validate a plain P3 PPM image before checking frame age, run:

```bash
python3 -m simulation.demo_camera_frame_status --validate-ppm /path/to/image.ppm
```

This option supports plain RGB P3 PPM images with a maximum color value
of 255 and no comments. Invalid input prints an error and exits with
status `1`. Without this option, the demo reads the file as bytes.

With validation enabled, the demo also prints the image width and
height in pixels. The built-in example is `2 x 1`. Without validation,
the demo reports the byte count but does not report image dimensions.

The demo then reads the image again and stores it with a new receipt
time, so the status returns to `available`. This demonstrates a new
file read, not a new camera capture.
The demo then reads the image again and stores it with a new receipt
time, so the status returns to `available`. This demonstrates a new
file read, not a new camera capture.
After a successful refresh, the demo also prints `Fresh frame bytes`
to show how many bytes it can read from the current frame.

### Validate a PNG or JPEG file

PNG and JPEG validation requires Pillow in the active Python environment.
This demo was tested with Pillow 12.3.0.

```bash
python3 -m pip install Pillow==12.3.0
python3 -m simulation.demo_camera_frame_status --validate-png-jpeg "/path/to/image.png"
```

Provide an image path when using `--validate-png-jpeg`. The demo
checks the file contents and reports the dimensions in pixels.
Raw file reads and PPM validation do not require Pillow.
PNG and JPEG images are limited to 16 million pixels, independently
of the 5 MiB file size limit.

## Get the current frame

Use `get_fresh_frame()` when you need the frame itself. It returns `None`
when no frame is stored or the stored frame has expired. If you need to
distinguish those cases, call `status()`.

```python
import time

frame = latest.get_fresh_frame(now=time.monotonic(), max_age_s=2.0)
if frame is not None:
    image_data = frame.image_data
```

Here, `latest` is a `LatestFrame` instance. The check time and the frame's
receipt time must come from the same clock.

## Run the two-frame sequence demo

```bash
python3 -m simulation.demo_frame_sequence
```

The demo reads a temporary `1 x 1` PPM image and waits about 2.1 seconds
for it to become stale. It then reads a different `2 x 1` image and
prints the dimensions of the current frame. No camera is required.
To simulate a missing second image, run:

```bash
python3 -m simulation.demo_frame_sequence --missing-second
```

The demo reports the missing file, keeps the first frame marked `stale`,
and prints `Fresh frame available: False`.
To run the sequence with your own P3 PPM images, supply both paths:

```bash
python3 -m simulation.demo_frame_sequence \
  --first "/path/to/first.ppm" --second "/path/to/second.ppm"
```

Both paths are required when using your own images. The
`--missing-second` option applies only to the built-in example.
If the first image cannot be read or validated, the demo prints an
error and exits with status `1`. If the second image cannot be loaded
after the first has expired, the demo reports the failure and shows
that no fresh frame is available.
To run the sequence with PNG or JPEG images, install Pillow in your Python
environment and supply both paths with `--validate-png-jpeg`:

```bash
python3 -m simulation.demo_frame_sequence --validate-png-jpeg \
  --first "/path/to/first.png" --second "/path/to/second.jpg"
```

The two files can use different formats. Without `--validate-png-jpeg`,
the sequence expects P3 PPM images.

The default frame age limit is 2 seconds. To run a shorter demo, use:

```bash
python3 -m simulation.demo_frame_sequence --max-age-s 0.1
```

The limit must be a finite, positive number of seconds.