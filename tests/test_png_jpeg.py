from io import BytesIO
from perception.offline_frame_source import read_frame_from_file
import pytest
pytest.importorskip("PIL")
from PIL import Image

from perception.png_jpeg import read_png_jpeg_dimensions


@pytest.mark.parametrize("image_format", ["PNG", "JPEG"])
def test_reads_dimensions_from_valid_image(image_format):
    with BytesIO() as buffer:
        with Image.new("RGB", (3, 2), color="red") as image:
            image.save(buffer, format=image_format)

        assert read_png_jpeg_dimensions(buffer.getvalue()) == (3, 2)


def test_rejects_text_disguised_as_png(tmp_path):
    path = tmp_path / "not-an-image.png"
    path.write_bytes(b"This is plain text.")

    with pytest.raises(ValueError, match="Expected a valid PNG or JPEG image"):
        read_png_jpeg_dimensions(path.read_bytes())

@pytest.mark.parametrize("image_format", ["PNG", "JPEG"])
def test_file_source_stores_validated_image_dimensions(tmp_path, image_format):
    path = tmp_path / "sample.bin"

    with Image.new("RGB", (3, 2), color="red") as image:
        image.save(path, format=image_format)

    frame = read_frame_from_file(path, validate_png_jpeg=True)

    assert frame.dimensions == (3, 2)

def test_rejects_image_above_pixel_limit(monkeypatch):
    monkeypatch.setattr("perception.png_jpeg.MAX_IMAGE_PIXELS", 6)

    with BytesIO() as buffer:
        with Image.new("RGB", (3, 3), color="red") as image:
            image.save(buffer, format="PNG")

        with pytest.raises(ValueError, match="pixel limit"):
            read_png_jpeg_dimensions(buffer.getvalue())