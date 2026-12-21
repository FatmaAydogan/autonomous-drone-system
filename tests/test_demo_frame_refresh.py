import pytest

from perception.camera_frame_status import ExampleFrame
from simulation import demo_camera_frame_status as demo


def test_failed_refresh_does_not_report_an_available_frame(monkeypatch, capsys):
    first_frame = ExampleFrame(image_data=b"first", received_at=10.0)
    reads = iter([first_frame, FileNotFoundError("image disappeared")])
    check_times = iter([10.0, 11.0, 13.0])

    def read_frame(*args, **kwargs):
        result = next(reads)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(demo, "read_demo_frame", read_frame)
    monkeypatch.setattr(demo.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(demo.time, "monotonic", lambda: next(check_times))
    monkeypatch.setattr("sys.argv", ["demo_camera_frame_status.py"])

    with pytest.raises(SystemExit) as exit_info:
        demo.main()

    output = capsys.readouterr()
    assert exit_info.value.code == 1
    statuses = [line.rsplit(": ", 1)[-1] for line in output.out.splitlines()]
    assert statuses == ["missing", "available", "stale"]
    assert "Could not refresh frame: image disappeared" in output.err

def test_successful_refresh_reports_bytes_from_the_new_frame(monkeypatch, capsys):
    frames = iter([
        ExampleFrame(image_data=b"old", received_at=10.0),
        ExampleFrame(image_data=b"new data", received_at=13.0),
    ])
    check_times = iter([10.0, 11.0, 13.0, 13.0])

    monkeypatch.setattr(demo, "read_demo_frame", lambda *args, **kwargs: next(frames))
    monkeypatch.setattr(demo.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(demo.time, "monotonic", lambda: next(check_times))
    monkeypatch.setattr("sys.argv", ["demo_camera_frame_status.py"])

    demo.main()

    lines = capsys.readouterr().out.splitlines()
    assert lines[-2].startswith("After reading again")
    assert lines[-2].endswith("Status: available")
    assert lines[-1] == "Fresh frame bytes: 8"

def test_directory_input_exits_with_read_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["demo_camera_frame_status.py", str(tmp_path)])

    with pytest.raises(SystemExit) as exit_info:
        demo.main()

    output = capsys.readouterr()
    assert exit_info.value.code == 1
    assert output.out == ""
    assert f"Could not read {tmp_path}:" in output.err