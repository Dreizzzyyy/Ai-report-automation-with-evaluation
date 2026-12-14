import argparse
import json
from pathlib import Path
from report_validation import parse_report
from jsonschema import ValidationError

def high_total_evidence_passes(actual, expected):
    total = expected["total_units"]
    cutoff = expected["cutoff_units"]
    return (
        actual.get("total_units") == total
        and actual.get("cutoff_units") == cutoff
        and total >= cutoff
    )


def recovered_evidence_passes(actual, expected):
    recorded = actual.get("total_recovered")
    return type(recorded) is int and recorded == expected["total_recovered"] == 1

parser = argparse.ArgumentParser()
parser.add_argument("--run-id", help="Score one logged six-case tuning run offline")
args = parser.parse_args()
references = json.loads(Path("evals/tuning_references.json").read_text())
schema = json.loads(Path("prompts/report_schema.json").read_text())

batch = "tuning" if args.run_id else "practice"
expected_cases = json.loads(Path(f"data/{batch}_batch.json").read_text())
print("Cases expected:", len(expected_cases))

report_files = {
    ("131-15-8856", "low_rating"): Path("data/gemini_445baa33d25b1577b7ce516d2ef11ecee1cc5c8f4291454b84bb3130b2313289.json"),
    ("303-96-2227", "low_rating"): Path("data/gemini_f8030831d78cbbf3857dfa3cde0424ef2d4c2b22f1ed0b0f488ea6e9693e979e.json"),
}

version = "v1"
if args.run_id:
    with Path("data/tuning_log.jsonl").open() as log:
        rows = [row for line in log if (row := json.loads(line))["run_id"] == args.run_id]
    expected_keys = {(case["invoice_id"], case["flag_type"]) for case in expected_cases}
    run_keys = {(row["invoice_id"], row["flag_type"]) for row in rows}
    if run_keys != expected_keys or len(rows) != len(expected_cases):
        parser.error("The run must contain exactly one outcome per expected tuning case.")
    versions = {row["prompt_version"] for row in rows}
    if len(versions) != 1:
        parser.error("The run must use a single prompt version.")
    version = versions.pop()
    # A later cache file must never turn an original request failure into a pass.
    report_files = {
        (row["invoice_id"], row["flag_type"]): Path(row["cache_file"])
        for row in rows if row["format_passed"]
    }

review_file = Path(f"evals/tuning_judgments_{version}.json")
reviews = json.loads(review_file.read_text())

clean_reports = {}

if args.run_id:
    fixture_path = Path("tests/fixtures/tuning_reports.json")
    clean_reports = json.loads(fixture_path.read_text())

scores = {}
for case in expected_cases:
    key = (case["invoice_id"], case["flag_type"])
    cache_file = report_files.get(key)
    has_fixture = bool(args.run_id) and str(cache_file) in clean_reports

    if cache_file is None or (not cache_file.is_file() and not has_fixture):        
        scores[key] = False
        print("Missing report:", key)
    else:
        scores[key] = None

for review in reviews:
    case_key = (review["invoice_id"], review["flag_type"])
    if case_key not in scores or (review.get("run_id") and review["run_id"] != args.run_id):
        continue
    human_passed = review["explanation_passed"] and review["next_step_passed"]
    review_label = "Assistant review passed:" if review.get("reviewer") == "assistant" else "Human passed:"
    print(review["invoice_id"], review["flag_type"], review_label, human_passed)

    if case_key in scores and not human_passed:
        scores[case_key] = False

    for reference in references:
        same_invoice = reference["invoice_id"] == review["invoice_id"]
        same_flag = reference["flag_type"] == review["flag_type"]
        if same_invoice and same_flag:
            print("Expected evidence:", reference["required_evidence"])

            if case_key in report_files:
                cache_file = report_files[case_key]
                if cache_file.is_file():
                    saved_reply = json.loads(cache_file.read_text())
                    report_text = saved_reply["candidates"][0]["content"]["parts"][0]["text"]

                elif args.run_id and str(cache_file) in clean_reports:
                    report_text = json.dumps(clean_reports[str(cache_file)])

                else:
                    scores[case_key] = False
                    print("Missing report:", case_key)
                    continue
                try:
                    report = parse_report(report_text, schema)
                except (json.JSONDecodeError, ValidationError) as error:
                    scores[case_key] = False
                    print("Format failed:", case_key, type(error).__name__)
                    continue

                print("Format passed:", True)
                actual = report["evidence_used"]
                expected = reference["required_evidence"]
                expected_flag = reference["flag_type"]

                if expected_flag == "low_rating":
                    actual_rating = actual.get("recorded_value")
                    expected_rating = reference["required_evidence"]["rating"]
                    print("Rating matches:", actual_rating == expected_rating)

                    cutoff = reference["required_evidence"]["cutoff"]
                    expected_rule = f"rating < {cutoff}"
                    evidence = report["evidence_used"]
                    actual_rule = evidence.get("triggered_rule", evidence.get("rule_triggered"))

                    accepted_rules = {
                        expected_rule,
                        f"rating is below {cutoff}",
                        f"flag a rating below {cutoff}",
                    }
                    rule_text = actual_rule.strip().lower().removesuffix(".") if isinstance(actual_rule, str) else ""
                    rule_matches = rule_text in accepted_rules
                    print("Rule matches:", rule_matches)
                    evidence_checks = {
                            "rating": actual_rating == expected_rating,
                            "rule": rule_matches,
                        }
                elif expected_flag == "high_total":
                    evidence_checks = {"high total": high_total_evidence_passes(actual, expected)}
                elif expected_flag == "total_recovered":
                    evidence_checks = {"recovery flag": recovered_evidence_passes(actual, expected)}
                else:
                    evidence_checks = {"recognized flag type": False}

                flag_matches = report["flag_type"] == reference["flag_type"]
                print("Flag matches:", flag_matches)

                checks = {
                    "flag": flag_matches,
                    **evidence_checks,
                    "explanation": review["explanation_passed"],
                    "next step": review["next_step_passed"],
                }
                overall_passed = all(checks.values())

                for name, passed in checks.items():
                    if not passed:
                        print("Failed check:", name)

                print("Overall:", "PASS" if overall_passed else "FAIL")
                scores[(review["invoice_id"], review["flag_type"])] = overall_passed

print("Case scores:", scores)

results = list(scores.values())

if results and None not in results:
    passed = results.count(True)
    total = len(results)
    percentage = f"{passed / total:.1%}" if args.run_id else f"{passed / total:.0%}"
    print(f"{batch.capitalize()} pass rate: {passed}/{total} ({percentage})")
