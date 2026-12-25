# Camera calibration input

This module reads declared calibration parameters. It does not perform camera
calibration or certify parameter accuracy.

## Supported format

The file must be UTF-8 JSON, at most 64 KiB, with exactly these fields:

| Field | Required value |
| --- | --- |
| `schema_version` | Integer `1` |
| `camera_model` | `"opencv-pinhole"` |
| `camera_id` | Nonempty camera identifier |
| `calibration_id` | Nonempty calibration identifier |
| `image_width` | Positive integer |
| `image_height` | Positive integer |
| `camera_matrix` | Three arrays of three finite numbers |
| `distortion_coefficients` | Array of 4, 5, 8, 12 or 14 finite numbers |

The camera matrix must have the form:

```text
[[fx, 0, cx], [0, fy, cy], [0, 0, 1]]
```

Both focal lengths must be positive. Fisheye models, duplicate keys,
unknown fields, numeric strings, booleans in numeric fields and non-finite
values are rejected. Numbers are not silently coerced.

## Loading and image-size validation

```python
from pathlib import Path

from perception.camera_calibration import load_camera_calibration

calibration = load_camera_calibration(Path("/path/to/calibration.json"))
```

Before using the parameters with an image, validate its dimensions:

```python
height, width = pixels.shape[:2]
calibration.require_image_size(width=width, height=height)
```

A size mismatch is rejected; parameters are not automatically scaled.
Matching dimensions alone do not prove the same crop, camera, zoom, focus
or lens configuration. Callers must establish that agreement separately.

File access errors propagate as `OSError`. Invalid file contents or
parameters raise `ValueError` or `TypeError`.

## Current scope

Calibration parameters are stored as immutable tuples.
The tests use synthetic parameters, not a measured camera calibration.

Validated CameraCalibration objects are used by the standalone
offline ArUco pose experiment and its synthetic tests.
The JSON calibration loader is not connected to the video preview
or an end-to-end pose estimation workflow.
No measured physical camera calibration or flight authority is established.

## Check a local video's first frame

```bash
python3 -m simulation.check_camera_calibration \
  "/path/to/calibration.json" "/path/to/video.avi" \
  --camera-id "expected-camera-id"
```

The checker loads the calibration, compares its camera ID with the
caller-declared expected identity, and validates the dimensions of the
first decoded frame. A mismatch or read failure exits with status 1.

A successful check exits with status 0. It does not authenticate the
video's camera origin, verify calibration accuracy, or check every frame.