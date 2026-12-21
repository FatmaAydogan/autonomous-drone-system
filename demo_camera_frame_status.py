import time
from pathlib import Path
from tempfile import TemporaryDirectory

from camera_frame_status import ExampleFrame, classify_frame_receipt


def main() -> None:
    max_age_s = 2.0

    with TemporaryDirectory() as folder:
        image_path = Path(folder) / "example.ppm"
        image_path.write_bytes(b"P3\n2 1\n255\n255 0 0  0 255 0\n")
        image_data = image_path.read_bytes()
        frame = ExampleFrame(image_data=image_data, received_at=time.monotonic())

        for wait_s in (0.0, max_age_s + 0.1):
            if wait_s > 0:
                time.sleep(wait_s)

            now = time.monotonic()
            age_s = now - frame.received_at
            status = frame.status(now=now, max_age_s=max_age_s)
            print(f"Age: {age_s:.3f} s | Status: {status}")

    missing_status = classify_frame_receipt(
        received_at=None, now=time.monotonic(), max_age_s=max_age_s
    )
    print(f"No frame received | Status: {missing_status}")


if __name__ == "__main__":
    main()