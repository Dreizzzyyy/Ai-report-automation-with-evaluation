import sqlite3
from pathlib import Path
import hashlib
import json
import argparse
from google.genai import types
from report_validation import parse_report
from dotenv import dotenv_values
from google import genai
from report_validation import get_valid_report
from flag_rules import flags_for_sale

parser = argparse.ArgumentParser()
parser.add_argument("--dry-run", action="store_true")
parser.add_argument("--limit", type=int, default=1)
args = parser.parse_args()

source = Path.home() / "projects/lab-data-pipeline/data/clean/retail_sales.db"
query = "SELECT invoice_id, rating, total_units, total_recovered FROM sales ORDER BY invoice_id"

with sqlite3.connect("data/processing_state.sqlite") as state_db:
    completed = set(state_db.execute(
        "SELECT invoice_id, flag_type FROM completed_reports"
    ))

pending_count = 0
pending_reports = []

pair_count = 0
with sqlite3.connect(source.as_uri() + "?mode=ro", uri=True) as db:
    for invoice_id, rating, total_units, total_recovered in db.execute(query):
        flags = flags_for_sale(rating, total_units, total_recovered)
        pair_count += len(flags)
        for flag in flags:
            if (invoice_id, flag) not in completed:
                pending_count += 1
                if len(pending_reports) < args.limit:
                    field, value, rule = {
                        "low_rating": ("rating", rating, {"operator": "<", "cutoff": 4.5}),
                        "high_total": ("total_units", total_units, {"operator": ">=", "cutoff_units": 9518250}),
                        "total_recovered": ("total_recovered", total_recovered, {"operator": "==", "value": 1}),
                    }[flag]

                    pending_reports.append({
                        "invoice_id": invoice_id,
                        "flag_type": flag,
                        field: value,
                        "rule": rule,
                    })

def process_report(report_input):
    template = Path("prompts/v1.txt").read_text()
    schema = Path("prompts/report_schema.json").read_text()
    facts = json.dumps(report_input, sort_keys=True)

    payload = {
        "model": "gemini-3.1-flash-lite",
        "contents": template.format(facts=facts, schema=schema),
        "config": {"temperature": 0, "response_mime_type": "application/json"},
    }

    payload_bytes = json.dumps(payload, sort_keys=True).encode()
    fingerprint = hashlib.sha256(payload_bytes).hexdigest()
    cache_file = Path("data") / f"gemini_{fingerprint}.json"
    print("Report cache:", "HIT" if cache_file.is_file() else "MISS")
    if not cache_file.is_file():
        key = dotenv_values(".env")["GEMINI_API_KEY"]
        options = {"timeout": 60000, "retry_options": {"attempts": 1}}
        replies = []

        with genai.Client(api_key=key, http_options=options) as client:
            def request_text():
                reply = client.models.generate_content(**payload)
                replies.append(reply)
                return reply.text or ""

            result = get_valid_report(request_text, json.loads(schema))

        report = result["report"]
        if report is not None and report["flag_type"] == report_input["flag_type"]:
            cache_file.write_text(replies[-1].model_dump_json(), encoding="utf-8")
        else:
            print("No valid matching report. Pair stays pending.")
            
    if cache_file.is_file():
        reply = types.GenerateContentResponse.model_validate_json(cache_file.read_text())
        report = parse_report(reply.text or "", json.loads(schema))
        print("Cached flag matches:", report["flag_type"] == report_input["flag_type"])
        if report["flag_type"] == report_input["flag_type"]:
            reports_dir = Path("data/reports")
            reports_dir.mkdir(exist_ok=True)

            invoice_id = report_input["invoice_id"]
            flag_type = report_input["flag_type"]
            report_path = reports_dir / f"{invoice_id}_{flag_type}.json"
            report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
            print("Saved draft:", report_path)
            
            with sqlite3.connect("data/processing_state.sqlite") as state_db:
                state_db.execute(
                    """
                    INSERT INTO completed_reports (invoice_id, flag_type, report_path)
                    VALUES (?, ?, ?)
                    ON CONFLICT (invoice_id, flag_type) DO NOTHING
                    """,
                    (invoice_id, flag_type, str(report_path)),
                )
                
            print("Recorded completion:", invoice_id, flag_type)

for report_input in pending_reports:
    print("Selected:", report_input["invoice_id"], report_input["flag_type"])
    if not args.dry_run:
        process_report(report_input)

print("Flagged invoice-and-flag pairs:", pair_count)
print("Pending reports:", pending_count)

