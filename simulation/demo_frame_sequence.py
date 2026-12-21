import time
from pathlib import Path
from tempfile import TemporaryDirectory

from perception.latest_frame import LatestFrame
from perception.offline_frame_source import read_frame_from_file


def main() -> None:
    latest = LatestFrame()
    max_age_s = 2.0

    with TemporaryDirectory() as folder:
        first_path = Path(folder) / "first.ppm"
        second_path = Path(folder) / "second.ppm"
        first_path.write_bytes(b"P3\n1 1\n255\n255 0 0\n")
        second_path.write_bytes(b"P3\n2 1\n255\n0 255 0  0 0 255\n")

        first = read_frame_from_file(first_path, validate_ppm=True)
        latest.update(first)

        print(f"First frame: {first.dimensions}")
        time.sleep(max_age_s + 0.1)
        print(
            "First frame after waiting:",
            latest.status(now=time.monotonic(), max_age_s=max_age_s),
        )


        second = read_frame_from_file(second_path, validate_ppm=True)
        latest.update(second)
        current = latest.get_fresh_frame(
            now=second.received_at, max_age_s=max_age_s
        )
        if current is not None:
            print(f"Current frame after second read: {current.dimensions}")


if __name__ == "__main__":
    main()