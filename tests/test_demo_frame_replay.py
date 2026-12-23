import pytest
from simulation import demo_frame_replay as demo


def test_replay_continues_after_invalid_image(tmp_path, capsys):
    first = tmp_path / "first.ppm"
    broken = tmp_path / "broken.ppm"
    last = tmp_path / "last.ppm"

    first.write_bytes(b"P3\n1 1\n255\n255 0 0\n")
    broken.write_bytes(b"This is not an image.")
    last.write_bytes(b"P3\n2 1\n255\n0 255 0  0 0 255\n")

    exit_code = demo.main([str(first), str(broken), str(last)])

    output = capsys.readouterr()
    assert exit_code == 1
    assert output.out.splitlines() == [
        "first.ppm: current frame (1, 1)",
        "last.ppm: current frame (2, 1)",
    ]
    assert "broken.ppm: skipped (Expected a P3 PPM image.)" in output.err

def test_replay_succeeds_when_all_images_are_valid(tmp_path, capsys):
    image = tmp_path / "valid.ppm"
    image.write_bytes(b"P3\n1 1\n255\n255 0 0\n")

    exit_code = demo.main([str(image)])

    output = capsys.readouterr()
    assert exit_code == 0
    assert output.out.splitlines() == ["valid.ppm: current frame (1, 1)"]
    assert output.err == ""

def test_replay_reports_stale_frame_after_skipping_invalid_image(
    tmp_path, monkeypatch, capsys
):
    first = tmp_path / "first.ppm"
    broken = tmp_path / "broken.ppm"
    first.write_bytes(b"P3\n1 1\n255\n255 0 0\n")
    broken.write_bytes(b"This is not an image.")

    clock = {"now": 10.0}
    original_read = demo.read_frame_from_file

    def read_with_test_clock(path, **kwargs):
        if path == broken:
            clock["now"] = 13.0
        return original_read(path, **kwargs)

    monkeypatch.setattr(demo.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(demo, "read_frame_from_file", read_with_test_clock)

    assert demo.main([str(first), str(broken)]) == 1

    output = capsys.readouterr()
    assert output.out.splitlines() == ["first.ppm: current frame (1, 1)"]
    assert "Stored frame status: stale" in output.err

@pytest.mark.parametrize(
    ("max_age_s", "expected_status"),
    [("2", "stale"), ("5", "available")],
)
def test_replay_waits_between_files_and_checks_frame_age(
    tmp_path, monkeypatch, capsys, max_age_s, expected_status
):
    first = tmp_path / "first.ppm"
    broken = tmp_path / "broken.ppm"
    last = tmp_path / "last.ppm"
    first.write_bytes(b"P3\n1 1\n255\n255 0 0\n")
    broken.write_bytes(b"This is not an image.")
    last.write_bytes(b"P3\n2 1\n255\n0 255 0  0 0 255\n")

    now = 10.0
    waits = []

    def advance_time(seconds):
        nonlocal now
        waits.append(seconds)
        now += seconds

    monkeypatch.setattr(demo.time, "monotonic", lambda: now)
    monkeypatch.setattr(demo.time, "sleep", advance_time)

    assert demo.main([
        "--interval-s", "3",
        "--max-age-s", max_age_s,
        str(first), str(broken), str(last),
    ]) == 1

    output = capsys.readouterr()
    assert waits == [3.0, 3.0]
    assert f"Stored frame status: {expected_status}" in output.err
    assert output.out.splitlines()[-1] == "last.ppm: current frame (2, 1)"

@pytest.mark.parametrize("value", ["-1", "61", "nan"])
def test_replay_rejects_invalid_interval(value, capsys):
    with pytest.raises(SystemExit) as error:
        demo.main([f"--interval-s={value}", "example.ppm"])

    output = capsys.readouterr()
    assert error.value.code == 2
    assert output.out == ""
    assert "--interval-s must be between 0 and 60 seconds." in output.err

def test_replay_continues_from_png_to_jpeg_after_invalid_file(tmp_path, capsys):
    image_module = pytest.importorskip("PIL.Image")

    first = tmp_path / "first.png"
    broken = tmp_path / "broken.png"
    last = tmp_path / "last.jpg"

    with image_module.new("RGB", (3, 2), "red") as image:
        image.save(first, format="PNG")
    broken.write_bytes(b"This is plain text.")
    with image_module.new("RGB", (2, 4), "blue") as image:
        image.save(last, format="JPEG")

    exit_code = demo.main([
        "--validate-png-jpeg",
        str(first),
        str(broken),
        str(last),
    ])

    output = capsys.readouterr()
    assert exit_code == 1
    assert output.out.splitlines() == [
        "first.png: current frame (3, 2)",
        "last.jpg: current frame (2, 4)",
    ]
    assert "broken.png: skipped (Expected a valid PNG or JPEG image.)" in output.err
