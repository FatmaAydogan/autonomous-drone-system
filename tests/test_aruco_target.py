import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from perception.aruco_target import ArucoTarget, find_aruco_target


def marker_image(marker_id=7):
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    marker = cv2.aruco.generateImageMarker(dictionary, marker_id, 120)
    gray = np.full((240, 320), 255, dtype=np.uint8)
    gray[60:180, 100:220] = marker
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)


@pytest.mark.parametrize("rotation", [0, 1, 2, 3])
def test_detects_expected_marker_and_preserves_pixels(rotation):
    pixels = np.ascontiguousarray(np.rot90(marker_image(), rotation))
    original = pixels.copy()

    target = find_aruco_target(pixels, expected_id=7)

    assert target is not None
    assert target.marker_id == 7
    height, width = pixels.shape[:2]
    assert target.center_px == pytest.approx(
        ((width - 1) / 2, (height - 1) / 2),
        abs=1.0,
    )
    assert len(target.corners_px) == 4
    np.testing.assert_array_equal(pixels, original)


def test_other_marker_id_is_not_selected():
    assert find_aruco_target(marker_image(8), expected_id=7) is None


def test_blank_image_has_no_target():
    pixels = np.full((240, 320, 3), 255, dtype=np.uint8)

    assert find_aruco_target(pixels, expected_id=7) is None


def test_duplicate_expected_ids_are_rejected():
    pixels = np.concatenate([marker_image(), marker_image()], axis=1)

    with pytest.raises(ValueError, match="Multiple markers"):
        find_aruco_target(pixels, expected_id=7)


@pytest.mark.parametrize("marker_id", [True, "7", -1, 50])
def test_invalid_expected_id_is_rejected(marker_id):
    with pytest.raises((TypeError, ValueError)):
        find_aruco_target(marker_image(), expected_id=marker_id)


@pytest.mark.parametrize("shape", [(0, 10, 3), (10, 10), (10, 10, 4)])
def test_invalid_shape_is_rejected(shape):
    with pytest.raises(ValueError):
        find_aruco_target(
            np.zeros(shape, dtype=np.uint8),
            expected_id=7,
        )
def test_projected_center_is_not_the_average_of_corners():
    target = ArucoTarget(
        marker_id=7,
        corners_px=(
            (0.0, 0.0),
            (200.0, 0.0),
            (140.0, 100.0),
            (40.0, 100.0),
        ),
    )

    # A square's projected center is the intersection of its diagonals.
    assert target.center_px == pytest.approx(
        (280.0 / 3.0, 200.0 / 3.0),
        abs=0.001,
    )


def test_detects_marker_under_perspective():
    pixels = marker_image()
    source = np.array(
        [(0, 0), (319, 0), (319, 239), (0, 239)],
        dtype=np.float32,
    )
    destination = np.array(
        [(40, 30), (560, 80), (470, 380), (100, 420)],
        dtype=np.float32,
    )
    transform = cv2.getPerspectiveTransform(source, destination)
    warped = cv2.warpPerspective(
        pixels,
        transform,
        (640, 480),
        borderValue=(255, 255, 255),
    )
    expected_center = cv2.perspectiveTransform(
        np.array([[[159.5, 119.5]]], dtype=np.float32),
        transform,
    )[0, 0]

    target = find_aruco_target(warped, expected_id=7)

    assert target is not None
    assert target.marker_id == 7
    assert target.center_px == pytest.approx(
        tuple(float(value) for value in expected_center),
        abs=2.0,
    )


def test_invalid_pixel_type_is_rejected():
    with pytest.raises(TypeError):
        find_aruco_target(None, expected_id=7)

    with pytest.raises(ValueError):
        find_aruco_target(
            np.zeros((100, 100, 3), dtype=np.float32),
            expected_id=7,
        )

@pytest.mark.parametrize("size", [24, 48, 96, 160])
def test_detects_expected_marker_at_different_pixel_sizes(size):
    dictionary = cv2.aruco.getPredefinedDictionary(
        cv2.aruco.DICT_4X4_50
    )
    marker = cv2.aruco.generateImageMarker(dictionary, 7, size)
    gray = np.full((300, 400), 255, dtype=np.uint8)
    x, y = 100, 70
    gray[y:y + size, x:x + size] = marker
    pixels = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)

    target = find_aruco_target(pixels, expected_id=7)

    assert target is not None
    assert target.marker_id == 7
    assert target.center_px == pytest.approx(
        (x + (size - 1) / 2, y + (size - 1) / 2),
        abs=1.0,
    )


def test_unrelated_marker_does_not_hide_expected_target():
    dictionary = cv2.aruco.getPredefinedDictionary(
        cv2.aruco.DICT_4X4_50
    )
    gray = np.full((300, 500), 255, dtype=np.uint8)
    gray[80:200, 40:160] = cv2.aruco.generateImageMarker(
        dictionary, 8, 120
    )
    gray[80:200, 300:420] = cv2.aruco.generateImageMarker(
        dictionary, 7, 120
    )

    target = find_aruco_target(
        cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR),
        expected_id=7,
    )

    assert target is not None
    assert target.marker_id == 7
    assert target.center_px == pytest.approx((359.5, 139.5), abs=1.0)


def test_half_occluded_marker_is_not_reported_as_target():
    pixels = marker_image()
    pixels[60:180, 160:220] = 255

    assert find_aruco_target(pixels, expected_id=7) is None

@pytest.mark.parametrize(
    ("center", "expected"),
    [
        ((100, 100), (0, 0)),
        ((120, 100), (20, 0)),
        ((80, 100), (-20, 0)),
        ((100, 120), (0, 20)),
        ((100, 80), (0, -20)),
    ],
)
def test_image_center_offset_direction(center, expected):
    x, y = center
    target = ArucoTarget(
        marker_id=7,
        corners_px=(
            (x - 10, y - 10),
            (x + 10, y - 10),
            (x + 10, y + 10),
            (x - 10, y + 10),
        ),
    )

    assert target.image_center_offset_px(
        width=201, height=201
    ) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("width", "height"),
    [(True, 201), (201, 1.5), (0, 201), (201, -1)],
)
def test_offset_rejects_invalid_image_dimensions(width, height):
    target = ArucoTarget(
        marker_id=7,
        corners_px=((20, 20), (60, 20), (60, 60), (20, 60)),
    )

    with pytest.raises((TypeError, ValueError)):
        target.image_center_offset_px(width=width, height=height)


def test_offset_rejects_center_outside_image():
    target = ArucoTarget(
        marker_id=7,
        corners_px=((220, 20), (260, 20), (260, 60), (220, 60)),
    )

    with pytest.raises(ValueError, match="outside the image"):
        target.image_center_offset_px(width=201, height=201)