# Offline video check

This check reads only the first decoded frame of a local video.
It does not open a camera, display the image, or process the entire video.

## Requirements

OpenCV and NumPy must be available in the active Python environment.
The check was tested with OpenCV 5.0.0.

## Run

From the repository root:

```bash
python3 -m simulation.check_offline_video "/path/to/video.avi"
```

On success, the command prints the frame width and height, then the pixel
data type, and exits with status `0`. The decoded frame uses BGR channel
order. Video support depends on the codecs available in the environment.

If the file cannot be opened or the first frame cannot be read, the
command prints an error and exits with status `1`. The video source is
released whether reading succeeds or fails.

## Iterate over video frames

Use `open_video_frames()` inside a `with` block:

```python
from pathlib import Path

from perception.offline_video_source import open_video_frames

with open_video_frames(Path("example.avi")) as frames:
    for frame in frames:
        height, width = frame.shape[:2]
        print(f"{width} x {height}")
```

The source yields one decoded BGR frame at a time. It is released when
the `with` block ends, including early exit or an exception.

A failed OpenCV read ends iteration. This alone does not distinguish
the normal end of the video from every possible decoding failure.
## Read frames with local delivery timestamps

```python
from pathlib import Path

from perception.offline_video_source import open_timestamped_video_frames

with open_timestamped_video_frames(Path("example.avi")) as frames:
    for frame in frames:
        print(frame.received_at, frame.pixels.shape)
```

Each frame records the local monotonic time when it is delivered by
the reader. This is not the camera capture time or the video's playback
timestamp. Reading the same file again produces new local delivery times.

The frame fields cannot be reassigned normally, but the pixel array
remains mutable. Keep iteration inside the `with` block so the video
source is released when processing ends.

## Run the timestamped video demo

```bash
python3 -m simulation.demo_timestamped_video "/path/to/video.avi" --max-frames 2
```

The demo prints the frame number, dimensions, and local delivery time.
It reads at most 10 frames by default. `--max-frames` must be a positive
integer. The source is released when the limit is reached.

Frames are decoded as quickly as the reader supplies them. Delivery
times are not the video's playback or capture timestamps.

## Frame freshness and demo errors

The timestamped demo prints each frame's receipt-age status using a
two-second limit. This measures time since local delivery, not the
age of the original camera measurement.

If no frames are decoded, the demo prints an error and exits with
status `1`. Reported read errors also produce status `1`. The video
source is released when processing stops, including error cases.

A failed OpenCV read may end iteration without identifying whether
the cause was normal end-of-file or a decoding problem.

The timestamped demo obtains pixels through `get_fresh_pixels()`.
If a frame exceeds the local receipt-age limit, it prints
`Pixels: skipped` without reporting image dimensions. This does not
verify the age of the original camera measurement.

## Preview a local video

Run the graphical preview from the repository root:

```bash
python3 -m simulation.demo_video_preview "/path/to/video.avi"
```

The preview requires OpenCV with GUI support and a desktop session.
It displays the frame number and local receipt age. Press Q or Esc,
close the window, or let the video finish to exit.

Only receipt-current pixels are displayed. Stale frames are replaced
with a black background and a status message. The displayed receipt age
does not establish when the camera captured the image.

The preview waits 33 milliseconds between frames. It does not synchronize
playback to the video's original frame rate or audio.

Annotations are drawn on a copy; source pixels remain unchanged.
The video source and created windows are cleaned up on exit.

### Detect a synthetic green region

```bash
python3 -m simulation.demo_video_preview "/path/to/video.avi" --detect-green
```

This optional demo highlights the largest connected green region with a
yellow bounding box. It reports `found`, `not found`, or
`skipped: stale frame`.

Detection uses fixed HSV thresholds and requires at least 100 connected
pixels. These are demonstration settings, not calibrated thresholds.
The result does not identify obstacles or safe landing locations.

Only receipt-current frames are processed. Receipt age is checked again
after detection; if the frame has expired, its image and detection are
hidden. Detection and annotations preserve the source pixels.

### Detect a declared ArUco target

```bash
python3 -m simulation.demo_video_preview "/path/to/video.avi" --aruco-id 7
```

The detector uses `DICT_4X4_50` and accepts target IDs from 0 to 49.
It outlines the expected marker and marks its projected center in pixels.
Image coordinates start at the top-left corner, with x increasing rightward
and y increasing downward.

Other marker IDs are ignored. No matching marker produces `not found`.
Multiple markers with the expected ID are ambiguous: the preview reports
an error and exits with status 1.

Only receipt-current frames are processed. Freshness is checked again
after detection; expired images and results are hidden. Source pixels
remain unchanged.

`--aruco-id` and `--detect-green` cannot be used together.
This prototype does not estimate distance or vehicle pose, verify a safe
landing area, or send landing commands. Synthetic tests do not establish
performance with a physical camera.

### Passive perception result integration

The ArUco preview packages detections as `PerceptionResult` values.
Each result retains a source observation containing the decoded frame's
original local receipt time, frame identifier and image dimensions.

Measurements contain the marker ID, four corner coordinates and projected
center in pixels. Processing start and completion times are recorded
separately. Unknown camera capture and result delivery times remain unknown.

A missing target produces `SensorStatus.MISSING` with no target measurements.
`perception_availability()` checks both processing age and source receipt age.
New processing does not refresh the original source timestamp.

The preview consumes this assessment before drawing detections and rechecks
frame freshness after processing. Results are not persisted or published to
a transport. This integration does not enable landing or navigation commands.

### Passive landing-target assessment

The ArUco preview wraps each perception result in a declared landing-target
report and evaluates it with `target_data_availability()` before drawing.

The contract specifies pixel units, image geometry, source identity and a
local monotonic clock session. Each preview run creates a new session ID.
Image coordinates have a top-left origin, with x rightward and y downward.

Rejected targets are not drawn; the preview displays the rejection reason.
A missing marker is reported as `not found`. Frame freshness is checked
again after processing and assessment.

The preview declares both producer and consumer metadata within one process.
This demonstrates contract compatibility, not independent verification of
camera geometry, clock synchronization or a safe landing location.
No landing or navigation commands are sent.
Synthetic detector checks also cover marker sizes of 24, 48, 96 and
160 pixels, selection among different marker IDs, and rejection of a
half-occluded marker. These examples do not establish a minimum reliable
target size or real-camera detection accuracy.
For accepted ArUco targets, the preview also displays the target center's
offset from the image center in pixels. Positive dx points rightward;
positive dy points downward. The image center is ((width - 1) / 2,
(height - 1) / 2).

This offset is not a distance in metres, a vehicle-frame direction or a
movement command. No alignment tolerance or landing decision is inferred.
ArUco perception results also contain `offset_x` and `offset_y` in pixels,
computed from the original source image dimensions. The landing contract
declares these fields explicitly. Missing dimensions or dimensions with
non-pixel units are rejected when packaging a detected target.