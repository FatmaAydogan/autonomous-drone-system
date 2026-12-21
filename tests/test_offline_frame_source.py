import pytest
from perception import offline_frame_source


def test_read_frame_preserves_file_bytes_and_receipt_time(tmp_path, monkeypatch):
    image_data = b"P3\n2 1\n255\n255 0 0 0 255 0\n"
    image_path = tmp_path / "example.ppm"
    image_path.write_bytes(image_data)

    monkeypatch.setattr(offline_frame_source.time, "monotonic", lambda: 42.0)

    frame = offline_frame_source.read_frame_from_file(image_path)

    assert frame.image_data == image_data
    assert frame.received_at == 42.0

def test_missing_file_raises_read_error(tmp_path):
    missing_path = tmp_path / "missing.ppm"

    with pytest.raises(FileNotFoundError):
        offline_frame_source.read_frame_from_file(missing_path)


def test_invalid_ppm_raises_validation_error(tmp_path):
    image_path = tmp_path / "invalid.ppm"
    image_path.write_bytes(b"This is not an image.")

    with pytest.raises(ValueError, match="Expected a P3 PPM image"):
        offline_frame_source.read_frame_from_file(image_path, validate_ppm=True)