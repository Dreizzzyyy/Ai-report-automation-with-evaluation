import hashlib
import json
from pathlib import Path
from dotenv import dotenv_values
from google import genai
from google.genai import types
from jsonschema import ValidationError
from report_validation import get_valid_report, parse_report
from time import perf_counter
from uuid import uuid4
import argparse


parser = argparse.ArgumentParser()
parser.add_argument("--batch", choices=["practice", "tuning", "held_out"], default="practice")
parser.add_argument("--prompt-version", choices=["v1", "v2", "v3"], default="v1")
parser.add_argument("--timeout-seconds", type=int, help="Limit the wait for each API attempt")
args = parser.parse_args()
http_options = {"retry_options": {"attempts": 1}}
if args.timeout_seconds is not None:
    if args.timeout_seconds <= 0:
        parser.error("--timeout-seconds must be positive")
    http_options["timeout"] = args.timeout_seconds * 1000

batch_file = Path("data") / f"{args.batch}_batch.json"
batch = json.loads(batch_file.read_text())

template = (Path("prompts") / f"{args.prompt_version}.txt").read_text()
schema = Path("prompts/report_schema.json").read_text()
schema_rules = json.loads(schema)
run_id = uuid4().hex

def count_tokens(replies, field, attempts):
    if len(replies) < attempts:
        return None
    total = 0
    for reply in replies:
        count = getattr(reply.usage_metadata, field, None)
        if count is None:
            return None
        total += count
    return total

for case in batch:
    api_attempts = 0
    fresh_replies = []
    request_errors = []
    facts = json.dumps(case, sort_keys=True)
    request = template.format(facts=facts, schema=schema)
    started = perf_counter()
    payload = {
        "model": "gemini-3.1-flash-lite",
        "contents": request,
        "config": {"temperature": 0, "response_mime_type": "application/json"}
    }

    payload_bytes = json.dumps(payload, sort_keys=True).encode()
    fingerprint = hashlib.sha256(payload_bytes).hexdigest()
    cache_file = Path("data") / f"gemini_{fingerprint}.json"
    status = "HIT" if cache_file.exists() else "MISS"
    print(case["invoice_id"], status)

    if status == "HIT":
        response = types.GenerateContentResponse.model_validate_json(cache_file.read_text())
        validation_errors = []
        try:
            report = parse_report(response.text or "", schema_rules)
        except (json.JSONDecodeError, ValidationError) as error:
            validation_errors.append(str(error))
            report = None
    else:
        key = dotenv_values(".env")["GEMINI_API_KEY"]
        with genai.Client(api_key=key, http_options=http_options) as client:
            def request_text():
                reply = client.models.generate_content(**payload)
                fresh_replies.append(reply)
                return reply.text or ""

            result = get_valid_report(request_text, schema_rules)
        api_attempts = result["attempts"]
        validation_errors = result["errors"]
        request_errors = result["request_errors"]
        report = result["report"]

    format_passed = report is not None
    if format_passed:
        print(" Format: PASS")
    elif request_errors and request_errors[-1]["attempt"] == api_attempts:
        print(" Request failed:", request_errors[-1]["reason"])
    else:
        print(" Format: FAIL", validation_errors[-1])

    if status == "MISS" and format_passed:
        cache_file.write_text(fresh_replies[-1].model_dump_json(), encoding="utf-8")
        print("Saved Gemini reply for", case["invoice_id"])

    input_tokens = count_tokens(fresh_replies, "prompt_token_count", api_attempts)
    output_tokens = count_tokens(fresh_replies, "candidates_token_count", api_attempts)
    new_tokens = count_tokens(fresh_replies, "total_token_count", api_attempts)
    

    entry = {
        "run_type": f"{args.batch}_batch",
        "prompt_version": args.prompt_version,
        "timeout_seconds": args.timeout_seconds,
        "cache_file": str(cache_file),
        "run_id": run_id,
        "invoice_id": case["invoice_id"],
        "flag_type": case["flag_type"],
        "format_passed": format_passed,
        "validation_errors": validation_errors,
        "request_errors": request_errors,
        "cache_hit": status == "HIT",
        "new_api_calls": api_attempts,
        "retries": max(0, api_attempts - 1),
        "new_tokens": new_tokens,
        "new_input_tokens": input_tokens,
        "new_output_tokens": output_tokens,
        "elapsed_ms": round((perf_counter() - started) * 1000, 2)
    }

    log_path = Path("data") / f"{args.batch}_log.jsonl"
    with log_path.open("a", encoding="utf-8") as log_file:
        log_file.write(json.dumps(entry) + "\n")
    print(f" Elapsed: {entry['elapsed_ms']:.2f} ms")
        
