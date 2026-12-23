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