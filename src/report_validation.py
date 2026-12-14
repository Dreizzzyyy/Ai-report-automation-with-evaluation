import json
from google.genai.errors import APIError
from jsonschema import validate, ValidationError
try:
    from httpx2 import TransportError
except ImportError:
    from httpx2 import TransportError

def parse_report(report_text, schema):
    report = json.loads(report_text)
    validate(instance=report, schema=schema)
    return report

def get_valid_report(get_reply, schema):
    errors = []
    request_errors = []
    report = None

    for attempt in (1, 2):
        try:
            reply = get_reply()
        except APIError as error:
            request_errors.append({"attempt": attempt, "reason": f"HTTP {error.code}"})
            if error.code in (408, 500, 502, 503, 504):
                continue
            break
        except TransportError as error:
            request_errors.append({"attempt": attempt, "reason": type(error).__name__})
            continue

        try:
            report = parse_report(reply, schema)
        except (json.JSONDecodeError, ValidationError) as error:
            errors.append(str(error))
            continue
        break

    return {"report": report, "attempts": attempt, "errors": errors, "request_errors": request_errors}
