import os
import sqlite3
import subprocess
import sys
from pathlib import Path


def test_rerun_selects_only_unfinished_flag(tmp_path):
    # Arrange one invoice that qualifies for both flags.
    invoice = "125-45-2293"
    source = tmp_path / "projects/lab-data-pipeline/data/clean/retail_sales.db"
    source.parent.mkdir(parents=True)
    with sqlite3.connect(source) as db:
        db.execute("CREATE TABLE sales (invoice_id, rating, total_units, total_recovered)")
        db.execute("INSERT INTO sales VALUES (?, 4.2, 10000, 1)", (invoice,))

    # Simulate a previous run that completed only the low-rating report.
    data = tmp_path / "data"
    data.mkdir()
    with sqlite3.connect(data / "processing_state.sqlite") as db:
        db.execute("CREATE TABLE completed_reports (invoice_id, flag_type)")
        db.execute("INSERT INTO completed_reports VALUES (?, 'low_rating')", (invoice,))

    # Act: ask the real runner what it would process.
    runner = Path(__file__).resolve().parents[1] / "src" / "run_reports.py"
    output = subprocess.check_output(
        [sys.executable, str(runner), "--dry-run", "--limit", "2"],
        cwd=tmp_path,
        env={**os.environ, "HOME": str(tmp_path)},
        text=True,
    )

    # Assert: exactly one flag was selected, and it was the unfinished one.
    selected = [line for line in output.splitlines() if line.startswith("Selected:")]
    assert selected == [f"Selected: {invoice} total_recovered"]