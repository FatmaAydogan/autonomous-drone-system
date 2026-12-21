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