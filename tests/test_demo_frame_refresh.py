import pytest

from perception.camera_frame_status import ExampleFrame
from simulation import demo_camera_frame_status as demo


def test_failed_refresh_does_not_report_an_available_frame(monkeypatch, capsys):
    clock = {"now": 10.0}
    first_frame = ExampleFrame(image_data=b"first", received_at=10.0)
    read_count = 0

    def read_frame(*args, **kwargs):
        nonlocal read_count
        read_count += 1
        if read_count == 1:
            return first_frame
        raise FileNotFoundError("image disappeared")

    def advance_time(seconds):
        clock["now"] += seconds

    monkeypatch.setattr(demo, "read_demo_frame", read_frame)
    monkeypatch.setattr(demo.time, "sleep", advance_time)
    monkeypatch.setattr(demo.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr("sys.argv", ["demo_camera_frame_status.py"])

    with pytest.raises(SystemExit) as exit_info:
        demo.main()

    output = capsys.readouterr()
    statuses = [line.rsplit(": ", 1)[-1] for line in output.out.splitlines()]

    assert exit_info.value.code == 1
    assert read_count == 2
    assert statuses == ["missing", "available", "stale"]
    assert "Could not refresh frame: image disappeared" in output.err


def test_successful_refresh_reports_bytes_from_the_new_frame(monkeypatch, capsys):
    clock = {"now": 10.0}
    read_count = 0

    def read_frame(*args, **kwargs):
        nonlocal read_count
        read_count += 1
        data = b"old" if read_count == 1 else b"new data"
        return ExampleFrame(image_data=data, received_at=clock["now"])

    def advance_time(seconds):
        clock["now"] += seconds

    monkeypatch.setattr(demo, "read_demo_frame", read_frame)
    monkeypatch.setattr(demo.time, "sleep", advance_time)
    monkeypatch.setattr(demo.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr("sys.argv", ["demo_camera_frame_status.py"])

    demo.main()

    output = capsys.readouterr()
    lines = output.out.splitlines()

    assert read_count == 2
    assert any("Status: stale" in line for line in lines)
    assert lines[-2].startswith("After reading again")
    assert lines[-2].endswith("Status: available")
    assert lines[-1] == "Fresh frame bytes: 8"
    assert output.err == ""


def test_directory_input_exits_with_read_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(
        "sys.argv", ["demo_camera_frame_status.py", str(tmp_path)]
    )

    with pytest.raises(SystemExit) as exit_info:
        demo.main()

    output = capsys.readouterr()
    assert exit_info.value.code == 1
    assert output.out == ""
    assert f"Could not read {tmp_path}:" in output.err