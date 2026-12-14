import json
from pathlib import Path

from src.report_validation import get_valid_report


def test_retries_after_invalid_json():
    schema = json.loads(Path("prompts/report_schema.json").read_text())
    valid_reply = Path("prompts/low_rating_example.json").read_text()
    replies = iter(["broken JSON", valid_reply])

    def fake_reply():
        return next(replies)

    result = get_valid_report(fake_reply, schema)

    assert result["attempts"] == 2
    assert result["report"] == json.loads(valid_reply)

def test_stops_after_two_invalid_replies():
    schema = json.loads(Path("prompts/report_schema.json").read_text())
    replies = iter(["first broken reply", "second broken reply"])

    def fake_reply():
        return next(replies)

    result = get_valid_report(fake_reply, schema)

    assert result["attempts"] == 2
    assert result["report"] is None
    assert len(result["errors"]) == 2