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
is later than the check time, the frame age is negative and the input is
rejected.

Receipt time tells us when the application got the frame. It does not
tell us when the camera captured it. Unknown capture time stays unknown.

`available` means the frame is within the receipt-age limit.
Neither `stale` nor `missing` provides evidence that the scene is clear.

Boolean values, unsupported types, non-finite numbers, and integers that
cannot be represented for the finiteness check are rejected.

## Run the offline demo

From the repository root, run:

```bash
python3 -m simulation.demo_camera_frame_status
```

The demo first prints `missing` because no frame has been stored yet.
It then stores a frame and prints `available`. After about 2.1 seconds,
it checks the same frame again and prints `stale`.

The demo then reads the image again and stores it with a new receipt
time. After a successful refresh, it checks the frame against the current
clock and prints `Fresh frame bytes` if the frame is still available.

This demonstrates a new file read, not a new camera capture.

No camera or extra Python packages are required for the built-in example.
The temporary image is removed when the demo finishes.

To use your own image, pass its path:

```bash
python3 -m simulation.demo_camera_frame_status "/path/to/image.png"
```

Without a validation option, the demo reads the file as bytes without
decoding the image. If the file cannot be read, it prints an error and
exits with status `1`.

The offline demo accepts files up to 5 MiB. If a file exceeds that
limit, the demo rejects it without reading the rest of the file.
Empty files are rejected even when image validation is disabled.

To validate a plain P3 PPM image before checking frame age, run:

```bash
python3 -m simulation.demo_camera_frame_status --validate-ppm "/path/to/image.ppm"
```

This option supports plain RGB P3 PPM images with a maximum color value
of 255 and no comments. Invalid input prints an error and exits with
status `1`.

With validation enabled, the demo also prints the image width and
height in pixels. The built-in PPM example is `2 x 1`. Without validation,
the demo reports the byte count but does not report image dimensions.

### Validate a PNG or JPEG file

PNG and JPEG validation requires Pillow in the active Python environment.
This demo was tested with Pillow 12.3.0.

```bash
python3 -m pip install Pillow==12.3.0
python3 -m simulation.demo_camera_frame_status --validate-png-jpeg "/path/to/image.png"
```

Provide an image path when using `--validate-png-jpeg`. The demo checks
the file contents and reports the dimensions in pixels.

If Pillow cannot be imported, PNG/JPEG validation reports an explanatory
error with an installation command. Raw file reads and PPM validation
do not require Pillow.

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

`LatestFrame.update()` rejects invalid or future receipt times before
replacing the stored frame. Rejected input leaves the stored frame
unchanged and does not prevent a later valid frame from being accepted.
Frames with older receipt times do not replace newer stored frames.

## Run the two-frame sequence demo

```bash
python3 -m simulation.demo_frame_sequence
```

By default, the demo reads a temporary `1 x 1` PPM image and waits
2.1 seconds. With the default two-second age limit, the first frame
then becomes stale. It reads a different `2 x 1` image and checks its
freshness against the current clock before reporting its dimensions.

If the second frame has already expired, for example because validation
took longer than the age limit, the demo prints
`Current frame after second read: unavailable`.

No camera is required.

To simulate a missing second image, run:

```bash
python3 -m simulation.demo_frame_sequence --missing-second
```

With the default settings, the demo reports the missing file, keeps the
first frame marked `stale`, and prints `Fresh frame available: False`.
This built-in scenario simulates a missing image and exits successfully.

To run the sequence with your own P3 PPM images, supply both paths:

```bash
python3 -m simulation.demo_frame_sequence \
  --first "/path/to/first.ppm" --second "/path/to/second.ppm"
```

Both paths are required when using your own images. The
`--missing-second` option applies only to the built-in example.

If either supplied image cannot be read or validated, the demo exits
with status `1`. If the second image fails, the demo reports the current
status of the first frame without changing its receipt time. Whether
that frame is still available depends on its age and the configured limit.

To run the sequence with PNG or JPEG images, install Pillow in your Python
environment and supply both paths with `--validate-png-jpeg`:

```bash
python3 -m simulation.demo_frame_sequence --validate-png-jpeg \
  --first "/path/to/first.png" --second "/path/to/second.jpg"
```

The two files can use different formats. Without `--validate-png-jpeg`,
the sequence expects P3 PPM images.

### Configure the age limit and wait separately

The default frame age limit is 2 seconds. The default wait between reads
is 2.1 seconds. To run a shorter demo, set both values:

```bash
python3 -m simulation.demo_frame_sequence --max-age-s 0.1 --wait-s 0.2
```

The frame age limit must be finite and positive. It does not determine
how long the demo waits. Use `--wait-s` to set the delay between reads.
The delay accepts finite values from 0 to 60 seconds, inclusive.

A large frame age limit does not increase the wait. Changing either
setting may change whether the first frame is still available after
the wait.

## Replay a list of images

```bash
python3 -m simulation.demo_frame_replay first.ppm second.ppm third.ppm
```

The replay reads P3 PPM files in the order supplied. It skips unreadable
or invalid files and continues with the next file. It exits with status
`0` if every file was read and validated, or `1` if any file was skipped.

When a file is skipped, the replay also reports the status of the last
stored frame without changing its receipt time.

To wait three seconds between files, run:

```bash
python3 -m simulation.demo_frame_replay --interval-s 3 first.ppm second.ppm
```

The first file is read immediately. The interval accepts finite values
from 0 to 60 seconds, inclusive. The default is 0 seconds.

To set the frame age limit independently of the replay interval, run:

```bash
python3 -m simulation.demo_frame_replay \
  --interval-s 3 --max-age-s 5 first.ppm second.ppm
```

The frame age limit defaults to 2 seconds and must be finite and positive.
If a file is skipped after a three-second wait, the previous frame can
still be available with a five-second age limit.

To replay PNG or JPEG files, install Pillow in the active Python
environment and use:

```bash
python3 -m simulation.demo_frame_replay --validate-png-jpeg \
  first.png broken.png last.jpg
```

Files can mix PNG and JPEG formats. Invalid files are skipped, and
processing continues with the next file. If any file is skipped, the
replay exits with status `1`. Without this option, it expects P3 PPM files.