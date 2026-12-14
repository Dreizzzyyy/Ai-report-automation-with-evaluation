import json
from pathlib import Path

import pytest
from jsonschema import ValidationError

from src.report_validation import parse_report


def test_rejects_invalid_confidence():
    schema = json.loads(Path("prompts/report_schema.json").read_text())
    report = json.loads(Path("prompts/low_rating_example.json").read_text())
    report["confidence"] = "maybe"

    with pytest.raises(ValidationError) as caught:
        parse_report(json.dumps(report), schema)

    assert list(caught.value.path) == ["confidence"]

def test_accepts_valid_report():
    schema = json.loads(Path("prompts/report_schema.json").read_text())
    report_text = Path("prompts/low_rating_example.json").read_text()

    report = parse_report(report_text, schema)

    assert report == json.loads(report_text)