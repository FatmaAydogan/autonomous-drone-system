import pytest

from perception.demo_ppm import validate_demo_ppm


def test_accepts_complete_two_pixel_image():
        assert validate_demo_ppm(b"P3\n2 1\n255\n255 0 0  0 255 0\n") == (2, 1)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        pytest.param(
            b"Bu bir resim degil.",
            "Expected a P3 PPM image",
            id="plain-text",
        ),
        pytest.param(
            b"P3\n2 1\n255\n255 0 0  0 255\n",
            "Incorrect number of color values",
            id="missing-color-value",
        ),
    ],
)
def test_rejects_invalid_image_data(data, message):
    with pytest.raises(ValueError, match=message):
        validate_demo_ppm(data)