import pytest

pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from perception.green_region import find_green_region


def test_finds_largest_region_and_preserves_source():
    pixels = np.zeros((80, 120, 3), dtype=np.uint8)
    pixels[10:20, 10:20] = (0, 255, 0)
    pixels[30:50, 60:90] = (0, 200, 0)
    original = pixels.copy()

    assert find_green_region(pixels) == (60, 30, 30, 20)
    np.testing.assert_array_equal(pixels, original)


@pytest.mark.parametrize("color", [(0, 0, 0), (0, 0, 255), (255, 0, 0)])
def test_non_green_image_has_no_detection(color):
    pixels = np.full((30, 40, 3), color, dtype=np.uint8)

    assert find_green_region(pixels) is None


def test_pixel_threshold_accepts_equality_and_rejects_smaller_region():
    pixels = np.zeros((30, 40, 3), dtype=np.uint8)
    pixels[5:15, 10:20] = (0, 255, 0)

    assert find_green_region(pixels, min_pixels=100) == (10, 5, 10, 10)
    assert find_green_region(pixels, min_pixels=101) is None


@pytest.mark.parametrize("shape", [(0, 10, 3), (10, 10), (10, 10, 4)])
def test_invalid_image_shape_is_rejected(shape):
    with pytest.raises(ValueError):
        find_green_region(np.zeros(shape, dtype=np.uint8))


@pytest.mark.parametrize("minimum", [True, 1.5, 0, -1])
def test_invalid_pixel_threshold_is_rejected(minimum):
    pixels = np.zeros((10, 10, 3), dtype=np.uint8)

    with pytest.raises((TypeError, ValueError)):
        find_green_region(pixels, min_pixels=minimum)


def test_invalid_pixel_type_is_rejected():
    with pytest.raises(TypeError):
        find_green_region(None)

    with pytest.raises(ValueError):
        find_green_region(np.zeros((10, 10, 3), dtype=np.float32))