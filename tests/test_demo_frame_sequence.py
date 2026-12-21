from simulation import demo_frame_sequence as demo


def test_sequence_replaces_stale_frame_with_second_image(monkeypatch, capsys):
    clock = {"now": 10.0}

    def advance_time(seconds):
        clock["now"] += seconds

    monkeypatch.setattr(demo.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(demo.time, "sleep", advance_time)

    demo.main()

    assert capsys.readouterr().out.splitlines() == [
        "First frame: (1, 1)",
        "First frame after waiting: stale",
        "Current frame after second read: (2, 1)",
    ]