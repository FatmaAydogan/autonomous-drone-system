import pytest

from simulation import demo_frame_sequence as demo


def test_sequence_replaces_stale_frame_with_second_image(monkeypatch, capsys):
    clock = {"now": 10.0}

    def advance_time(seconds):
        clock["now"] += seconds

    monkeypatch.setattr(demo.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(demo.time, "sleep", advance_time)

    demo.main([])

    assert capsys.readouterr().out.splitlines() == [
        "First frame: (1, 1)",
        "First frame after waiting: stale",
        "Current frame after second read: (2, 1)",
    ]


def test_sequence_keeps_first_frame_stale_when_second_file_is_missing(
    monkeypatch, capsys
):
    clock = {"now": 10.0}

    def advance_time(seconds):
        clock["now"] += seconds

    monkeypatch.setattr(demo.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(demo.time, "sleep", advance_time)

    demo.main(["--missing-second"])

    assert capsys.readouterr().out.splitlines() == [
        "First frame: (1, 1)",
        "First frame after waiting: stale",
        "Second frame: file not found",
        "Stored frame status: stale",
        "Fresh frame available: False",
    ]


def test_sequence_reads_both_supplied_files(tmp_path, monkeypatch, capsys):
    first_path = tmp_path / "first.ppm"
    second_path = tmp_path / "second.ppm"
    first_path.write_bytes(b"P3\n3 1\n255\n255 0 0  0 255 0  0 0 255\n")
    second_path.write_bytes(b"P3\n1 2\n255\n255 0 0  0 0 255\n")

    clock = {"now": 10.0}

    def advance_time(seconds):
        clock["now"] += seconds

    monkeypatch.setattr(demo.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(demo.time, "sleep", advance_time)

    demo.main(["--first", str(first_path), "--second", str(second_path)])

    assert capsys.readouterr().out.splitlines() == [
        "First frame: (3, 1)",
        "First frame after waiting: stale",
        "Current frame after second read: (1, 2)",
    ]


@pytest.mark.parametrize("option", ["--first", "--second"])
def test_sequence_requires_both_image_paths(option, capsys):
    with pytest.raises(SystemExit) as error:
        demo.main([option, "example.ppm"])

    assert error.value.code == 2
    assert "--first and --second must be supplied together." in capsys.readouterr().err


def test_sequence_reports_unreadable_first_image(tmp_path, capsys):
    first_path = tmp_path / "missing.ppm"
    second_path = tmp_path / "second.ppm"

    with pytest.raises(SystemExit) as error:
        demo.main(["--first", str(first_path), "--second", str(second_path)])

    output = capsys.readouterr()
    assert error.value.code == 1
    assert output.out == ""
    assert "Could not read first image:" in output.err


def test_sequence_keeps_first_frame_stale_when_second_image_is_invalid(
    tmp_path, monkeypatch, capsys
):
    first_path = tmp_path / "first.ppm"
    second_path = tmp_path / "second.ppm"
    first_path.write_bytes(b"P3\n1 1\n255\n255 0 0\n")
    second_path.write_bytes(b"This is not an image.")

    clock = {"now": 10.0}

    def advance_time(seconds):
        clock["now"] += seconds

    monkeypatch.setattr(demo.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(demo.time, "sleep", advance_time)

    with pytest.raises(SystemExit) as error:
        demo.main(["--first", str(first_path), "--second", str(second_path)])

    assert error.value.code == 1

    lines = capsys.readouterr().out.splitlines()
    assert "Second frame: could not load image (Expected a P3 PPM image.)" in lines
    assert lines[-2:] == ["Stored frame status: stale", "Fresh frame available: False"]


def test_sequence_reads_png_then_jpeg(tmp_path, monkeypatch, capsys):
    image_module = pytest.importorskip("PIL.Image")

    first_path = tmp_path / "first.png"
    second_path = tmp_path / "second.jpg"
    with image_module.new("RGB", (3, 2), "red") as image:
        image.save(first_path, format="PNG")
    with image_module.new("RGB", (2, 4), "blue") as image:
        image.save(second_path, format="JPEG")

    now = 10.0

    def advance_time(seconds):
        nonlocal now
        now += seconds

    monkeypatch.setattr(demo.time, "monotonic", lambda: now)
    monkeypatch.setattr(demo.time, "sleep", advance_time)

    demo.main([
        "--first", str(first_path),
        "--second", str(second_path),
        "--validate-png-jpeg",
    ])

    assert capsys.readouterr().out.splitlines() == [
        "First frame: (3, 2)",
        "First frame after waiting: stale",
        "Current frame after second read: (2, 4)",
    ]


def test_png_jpeg_mode_requires_image_paths(capsys):
    with pytest.raises(SystemExit) as error:
        demo.main(["--validate-png-jpeg"])

    output = capsys.readouterr()
    assert error.value.code == 2
    assert output.out == ""
    assert "--validate-png-jpeg requires --first and --second." in output.err


def test_sequence_uses_custom_age_limit(monkeypatch, capsys):
    now = 10.0
    waits = []

    def advance_time(seconds):
        nonlocal now
        waits.append(seconds)
        now += seconds

    monkeypatch.setattr(demo.time, "monotonic", lambda: now)
    monkeypatch.setattr(demo.time, "sleep", advance_time)

    demo.main(["--max-age-s", "0.1", "--wait-s", "0.2"])

    assert waits == pytest.approx([0.2])
    assert "First frame after waiting: stale" in capsys.readouterr().out


@pytest.mark.parametrize("value", ["0", "nan", "inf"])
def test_sequence_rejects_invalid_age_limit(value, capsys):
    with pytest.raises(SystemExit) as error:
        demo.main(["--max-age-s", value])

    output = capsys.readouterr()
    assert error.value.code == 2
    assert output.out == ""
    assert "--max-age-s must be finite and positive." in output.err


def test_slow_validation_does_not_make_second_frame_fresh(monkeypatch, capsys):
    from perception import offline_frame_source

    clock = {"now": 10.0}
    validation_count = 0
    original_validate = offline_frame_source.validate_demo_ppm

    def advance_time(seconds):
        clock["now"] += seconds

    def validate_with_delay(data):
        nonlocal validation_count
        validation_count += 1
        dimensions = original_validate(data)
        if validation_count == 2:
            clock["now"] += 3.0
        return dimensions

    monkeypatch.setattr(demo.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(demo.time, "sleep", advance_time)
    monkeypatch.setattr(
        offline_frame_source, "validate_demo_ppm", validate_with_delay
    )

    demo.main([])

    lines = capsys.readouterr().out.splitlines()
    assert validation_count == 2
    assert lines[-1] == "Current frame after second read: unavailable"


@pytest.mark.parametrize("value", ["-1", "61", "1e300", "nan", "inf"])
def test_sequence_rejects_invalid_wait(value, capsys):
    with pytest.raises(SystemExit) as error:
        demo.main([f"--wait-s={value}"])

    output = capsys.readouterr()
    assert error.value.code == 2
    assert output.out == ""
    assert "--wait-s must be between 0 and 60 seconds." in output.err


def test_large_age_limit_does_not_increase_wait(monkeypatch, capsys):
    clock = {"now": 10.0}
    waits = []

    def advance_time(seconds):
        waits.append(seconds)
        clock["now"] += seconds

    monkeypatch.setattr(demo.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(demo.time, "sleep", advance_time)

    demo.main(["--max-age-s", "1e300"])

    assert waits == [2.1]
    assert "First frame after waiting: available" in capsys.readouterr().out