import shutil
import subprocess
import sys
from pathlib import Path
import json


def test_missing_report_stays_in_denominator(tmp_path):
    project = Path(__file__).resolve().parents[1]
    data = tmp_path / "data"
    data.mkdir()

    # Use the project's scoring rules and the two expected practice cases.
    for folder in ("evals", "prompts"):
        (tmp_path / folder).symlink_to(project / folder, target_is_directory=True)
    shutil.copy(project / "data" / "practice_batch.json", data)

    # Copy only the passing report for invoice 131-15-8856.
    passing_report = "gemini_445baa33d25b1577b7ce516d2ef11ecee1cc5c8f4291454b84bb3130b2313289.json"
    fixture = project / "tests/fixtures/low_rating_131-15-8856.json"
    report_text = fixture.read_text()

    response = {
        "candidates": [
            {"content": {"parts": [{"text": report_text}]}}
        ]
    }

    (data / passing_report).write_text(json.dumps(response))
    run = subprocess.run(
        [sys.executable, str(project / "src" / "source_tuning.py")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )

    assert "Missing report: ('303-96-2227', 'low_rating')" in run.stdout
    assert "Practice pass rate: 1/2 (50%)" in run.stdout