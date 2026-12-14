# Architecture and evaluation decisions

## How the files connect

### Follow one invoice

Start at `src/run_reports.py`. It coordinates the other files. Each arrow says what crosses the connection.

```mermaid
flowchart TD
    DB[("Project 1 · retail_sales.db")] -->|sales rows, read only| Run["src/run_reports.py"]
    Rules["src/flag_rules.py"] -->|flags for each row| Run
    State[("data/processing_state.sqlite")] -->|already completed invoice and flag pairs| Run
    Prompt["prompts/v1.txt<br/>prompts/report_schema.json"] -->|instructions and required fields| Run
    Cache["data/gemini_*.json"] -->|saved reply on a cache hit| Run
    Run -->|request on a cache miss, using the key from .env| API["Gemini API"]
    API -->|new reply| Run
    Run -->|check reply against schema| Validate["src/report_validation.py"]
    Validate -->|parsed report if valid| Run
    Run -->|cache a valid new reply with a matching flag| Cache
    Run -->|save matching draft| Draft["data/reports/<br/>one JSON per invoice and flag"]
    Run -->|record pair and path after saving draft| State
```

For example, invoice `125-45-2293` has a rating of **4.2**, below the **4.5** cutoff. Its recovery marker also equals **1**. The same row produced two files, [the low-rating draft](../data/reports/125-45-2293_low_rating.json) and [the recovered-total draft](../data/reports/125-45-2293_total_recovered.json). The completion table tracks each draft separately.

### Follow one tuning case

```mermaid
flowchart TD
    Cases["data/tuning_batch.json"] -->|invoice facts and rule| Batch["src/run_batch.py"]
    Prompt["prompts/v1.txt, v2.txt or v3.txt<br/>prompts/report_schema.json"] -->|selected prompt and schema| Batch
    Batch -->|reuse a reply or call Gemini and save a valid reply| Cache["data/gemini_*.json"]
    Batch -->|check reply format| Validate["src/report_validation.py"]
    Batch -->|append one outcome per case| Log["data/tuning_log.jsonl"]
    Log -->|outcomes and cache paths for the run| Score["src/source_tuning.py"]
    Cases -->|all cases expected in the score| Score
    Cache -->|saved reply text| Score
    Ref["evals/tuning_references.json"] -->|expected facts| Score
    Reviews["evals/tuning_judgments_v1.json, v2 or v3"] -->|review of explanation and next step| Score
    Score -->|parse saved report with the schema| Validate
    Score -->|print| Result["Case checks and tuning pass rate"]
```

The tuning scorer uses the expected case list to count a missing reply as a failure. The references and review judgments enter at scoring time. Gemini receives the invoice facts, rule, prompt and schema.

| Also in the workspace | How it connects |
| --- | --- |
| `src/first_call.py` | Reads `data/first_request.json` and the report schema, builds its own prompt and prints the reply and token usage. It uses the same cache naming scheme as the runners. |
| Held-out evaluation | `run_batch.py` reads `data/held_out_batch.json` and writes `data/held_out_log.jsonl`. In `evals/`, `held_out_config.json` records the frozen settings, `test_references.json` holds expected answers, `rubric.md` defines the review criteria, and `held_out_judgments.json` records reviews. The reconciled outcome is in `held_out_results.json`. |
| `tests/` | The three rule-test files exercise `flag_rules.py`. Validation and retry tests exercise `report_validation.py` using local examples or fake replies. The missing-report test runs `source_tuning.py`, and the rerun test runs `run_reports.py` against temporary databases. |

## One invoice, two jobs

Project 1 owns the cleaned sales data. Project 3 opens its SQLite database with `mode=ro`, selects invoice ID, rating, stored amount and recovery marker from `sales`, and keeps drafts, cache files and processing state in its own directory. Python selects cases. Gemini receives the facts for one flag and drafts a report for an analyst.

Invoice `125-45-2293` illustrates why the processing key includes the flag. Its rating of 4.2 triggers `low_rating`. Its recovery marker of 1 independently triggers `total_recovered`. An analyst reviewing the first report can look for customer feedback. For the second, they can compare the source row with the recovery rule. Saving the first draft leaves the second job eligible. [Flag rules](../src/flag_rules.py) · [Reporting runner](../src/run_reports.py)

## Selecting cases for review

- **Rating.** Of 1,000 invoices, 992 had a recorded rating. A cutoff below 5 selected 150 rows. The chosen cutoff below 4.5 selected 84 and reduced the review workload. A rating of exactly 4.5 and a missing rating both skip this rule.
- **Amount.** Project 1 stores the monetary total multiplied by 10,000. The tenth-highest total in this snapshot was 9,518,250 stored units. Using an inclusive threshold selected ten invoices, including `325-77-6186` at exactly 951.8250. This is a fixed review threshold derived from that snapshot. Later runs reuse the stored cutoff.
- **Recovery.** A value of 1 selected 21 invoices. It establishes that Project 1 reconstructed the total. Establishing why it needed reconstruction requires the source row and the recovery logic.

These thresholds support repeatable decisions before any API request. They can highlight records worth inspecting, but a flag alone cannot establish an error, overcharge, refund, or poor service.

## Request, validation and retry

The request contains one case, its rule, a versioned prompt and the JSON schema. The six output fields are `flag_type`, `summary`, `likely_cause`, `evidence_used`, `suggested_next_step` and `confidence`. The allowed confidence values are low, medium and high. Confidence describes how clearly the facts establish that the rule fired. The prompt asks for “insufficient evidence” when the underlying cause is unknown. [Baseline prompt](../prompts/v1.txt) · [Report schema](../prompts/report_schema.json)

The runner hashes the serialized request with SHA-256. Changing the invoice facts, prompt text, schema text, model or generation settings changes the cache key. A hit reuses a saved Gemini response. A miss sends the request. Both paths parse and validate the report. The reporting runner also checks the returned flag against the requested one before saving the draft.

The validation helper allows up to two attempts. Malformed JSON, schema failures, transport errors and selected transient API errors can trigger the second attempt. A failed generation leaves the pair pending. The reporting path checks structure and flag identity. Assessing whether a claimed cause or proposed action is supported requires the evaluation rubric. [Validation and retries](../src/report_validation.py) · [Rubric](../evals/rubric.md)

## Processing state

The reporting runner loads completed `(invoice_id, flag_type)` pairs, scans the source in invoice ID order, and selects up to the requested limit. For each successful pair it writes the draft and then records its path. The composite primary key prevents duplicate completion rows. The pending count printed at the end reflects the scan at the start of that invocation. A subsequent preview shows the updated count.

The runner expects an existing completion table. To initialize it in a fresh Project 3 directory, run this once from the project root in Ubuntu or WSL. The command creates the directory and table if needed and preserves existing rows.

```bash
.venv/bin/python - <<'PY'
import sqlite3
from pathlib import Path

Path("data").mkdir(exist_ok=True)
with sqlite3.connect("data/processing_state.sqlite") as db:
    db.execute("""
        CREATE TABLE IF NOT EXISTS completed_reports (
            invoice_id TEXT NOT NULL,
            flag_type TEXT NOT NULL,
            report_path TEXT NOT NULL,
            PRIMARY KEY (invoice_id, flag_type)
        )
    """)
PY
```

A cron preview in WSL ran the equivalent of `src/run_reports.py --dry-run --limit 2` from the project root using the virtual environment's Python. It logged two selections and left 108 pending pairs. The every-minute preview entry was disabled after verification. The demonstration used sequential runs. Overlapping live invocations could select the same pending pair before either records completion.

## Evaluation design

One case is one invoice ID paired with one flag. The 6 tuning cases and 12 held-out cases use disjoint invoice IDs. Keeping every flag from an invoice in the same group prevents a tuning example from exposing that invoice to the final test. Equal coverage of the three flag types makes failures easy to inspect, while the small, deliberately balanced sample limits generalization to the whole dataset. [Tuning references](../evals/tuning_references.json) · [Held-out selection](../evals/test_selection.json) · [Held-out references](../evals/test_references.json)

References record the expected evidence, supported conclusion and a reasonable follow-up. Only the invoice facts and rule enter the model request. Automatic checks handle format, flag identity and evidence. Recorded reviewer judgments cover explanation and next-step quality, allowing equivalent wording. Every required check must pass. The denominator comes from the expected cases, so a missing report contributes a failure. [Tuning scorer](../src/source_tuning.py) · [Scoring rubric](../evals/rubric.md)

## Prompt comparison

The following counts come from the six-case tuning runs. Each column counts cases passing that check out of all six expected cases. Missing reports contribute zero. **Evidence** requires every applicable automatic evidence check to pass.

| Version | Format | Flag | Evidence | Explanation | Next step | Overall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| v1 | 5 | 5 | 2 | 1 | 1 | 1 |
| v2 | 4 | 4 | 2 | 0 | 2 | 0 |
| v3 | 6 | 6 | 1 | 2 | 4 | 0 |

The baseline had two cache hits and one case with no usable report. V2 added a definition of `total_recovered`. Two cases lacked usable reports, and the recorded semantic judgments for this run are labeled as assistant reviews. V3 kept that definition and specified the monetary scale. For `131-15-8856`, the reviewer accepted the v3 explanation and action, but the automatic scorer could not read the rating and comparison from the returned evidence keys. The schema allows an object for `evidence_used` while the scorer expects specific keys inside it. More precise wording improved some judgments without producing an overall pass.

Replay a run from the project root with `.venv/bin/python src/source_tuning.py --run-id RUN_ID`, replacing `RUN_ID` with a value below. The recorded responses and judgments are local. A later replay of cached responses incurs zero new model calls.

| Version | Scored run ID | Cache hits | New API attempts | Known new tokens |
| --- | --- | ---: | ---: | ---: |
| v1 | `312f9be190924b928e62eb98374d2720` | 2 | 5 | 1,468 |
| v2 | `992bb1312b934f5aa1143fedb0b43337` | 1 | 8 | 1,015 |
| v3 | `720785b0217544e392678a892603fba8` | 0 | 6 | 3,330 |

These totals cover the indicated executions. The logs also contain a partial v2 run and a cache-only v3 replay. The model-cost estimate for the scored runs is $0 on the recorded free tier. Failed requests can leave usage unknown. [Batch log](../data/tuning_log.jsonl) · [Original baseline notes](experiments.md)

## Interpreting the held-out result

The frozen configuration records v1, Gemini 3.1 Flash-Lite, temperature 0, JSON output, a 60-second timeout per attempt and up to two attempts per case. It includes hashes of the prompt, schema and rubric. The evaluation was interrupted and reconciled across three executions using the first logged outcome per pair. Invoice `379-17-6588` exhausted both attempts with timeouts. A later reply stayed excluded. A separate interrupted request for `566-19-5475` had uncertain eligibility, and its reviewed reply failed on content in any event. [Frozen configuration](../evals/held_out_config.json) · [Per-case decisions and usage](../evals/held_out_results.json)

Invoice `411-77-0180` was the only case to pass all checks. Across the three flag groups, low rating passed 1/4, high total 0/4 and total recovered 0/4. One low-rating failure exposed the scorer's evidence-key limitation. Other reports inferred causes or asked reviewers to check item counts for a monetary flag. The resulting 1/12 is evidence about this frozen configuration on these cases. Any future version informed by their outcomes needs a new independent set for a fresh final score.

## What the tests establish

The 13 offline pytest cases cover seven flag-rule checks, two validation checks, two retry checks, one missing-report scoring check and one rerun check. The retry tests use a fake reply function. The scoring test isolates a saved response in a temporary directory and checks for 1/2 when the other report is missing. The rerun test uses temporary SQLite data and completion state to check that a second flag on the same invoice remains eligible. The quality of generated explanations is measured separately by the held-out evaluation. [Test suite](../tests/)
