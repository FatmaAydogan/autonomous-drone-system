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

def test_receipt_time_is_recorded_before_validation(tmp_path, monkeypatch):
    image_data = b"P3\n2 1\n255\n255 0 0 0 255 0\n"
    image_path = tmp_path / "example.ppm"
    image_path.write_bytes(image_data)
    clock = {"now": 42.0}

    def validate_and_advance_time(data):
        assert data == image_data
        clock["now"] = 43.0

    monkeypatch.setattr(offline_frame_source.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(offline_frame_source, "validate_demo_ppm", validate_and_advance_time)

    frame = offline_frame_source.read_frame_from_file(image_path, validate_ppm=True)

    assert clock["now"] == 43.0
    assert frame.received_at == 42.0

@pytest.mark.parametrize(
    ("validate_ppm", "expected_dimensions"),
    [(True, (2, 1)), (False, None)],
)
def test_frame_dimensions_are_stored_only_when_validated(
    tmp_path, validate_ppm, expected_dimensions
):
    image_path = tmp_path / "example.ppm"
    image_path.write_bytes(b"P3\n2 1\n255\n255 0 0  0 255 0\n")

    frame = offline_frame_source.read_frame_from_file(
        image_path, validate_ppm=validate_ppm
    )

    assert frame.dimensions == expected_dimensions

def test_file_at_byte_limit_is_accepted(tmp_path):
    image_path = tmp_path / "example.bin"
    image_path.write_bytes(b"1234")

    frame = offline_frame_source.read_frame_from_file(image_path, max_bytes=4)

    assert frame.image_data == b"1234"


def test_file_over_byte_limit_is_rejected(tmp_path):
    image_path = tmp_path / "example.bin"
    image_path.write_bytes(b"12345")

    with pytest.raises(ValueError, match="Image exceeds the 4-byte limit"):
        offline_frame_source.read_frame_from_file(image_path, max_bytes=4)

def test_empty_file_is_rejected_without_ppm_validation(tmp_path):
    image_path = tmp_path / "empty.bin"
    image_path.write_bytes(b"")

    with pytest.raises(ValueError, match="Image file is empty"):
        offline_frame_source.read_frame_from_file(image_path, validate_ppm=False)

def test_missing_pillow_gives_an_actionable_error(tmp_path, monkeypatch):
    import sys

    image_path = tmp_path / "example.png"
    image_path.write_bytes(b"example image bytes")
    monkeypatch.setitem(sys.modules, "PIL", None)

    with pytest.raises(ValueError, match="PNG/JPEG validation requires Pillow") as error:
        offline_frame_source.read_frame_from_file(
            image_path, validate_png_jpeg=True
        )

    assert "python3 -m pip install Pillow" in str(error.value)

    frame = offline_frame_source.read_frame_from_file(image_path)
    assert frame.image_data == b"example image bytes"