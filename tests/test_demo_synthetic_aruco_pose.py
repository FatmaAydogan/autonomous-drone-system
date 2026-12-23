import pytest

pytest.importorskip("cv2")
pytest.importorskip("numpy")

from simulation import demo_synthetic_aruco_pose as demo


def test_demo_reports_candidates_without_claiming_physical_verification(capsys):
    demo.main()

    output = capsys.readouterr()
    lines = output.out.splitlines()
    candidates = [
        line for line in lines
        if line.startswith("Candidate ") and " | " in line
    ]

    assert output.err == ""
    assert lines[0] == "SYNTHETIC EXPERIMENT — no camera measurement."
    assert "Candidate count: 2" in lines
    assert len(candidates) == 2
    assert any(
        "Translation (m): x=0.030000, y=-0.020000, z=1.200000"
        in line
        for line in candidates
    )
    assert "No candidate is selected as a verified physical pose." in lines