# AI Report Automation with Evaluation

This Python workflow helps a retail analyst decide what to check on a flagged invoice. It reads a public practice dataset from a SQLite database, applies three review rules, and asks Gemini to draft one explanation per flag. For example, a customer rating of 4.4 explains why the low-rating rule fired. To investigate why the customer gave that score, the analyst can check whether they left feedback.

**Held-out report quality: 1 of 12 cases passed every check (8.3%).** Gemini often identified the right flag but gave an unsupported explanation or suggested investigating the wrong thing. **Workflow tests: 13 of 13 passed.** These cover software behavior such as threshold boundaries, retries, scoring a missing report, and skipping completed work on a rerun.

## How an invoice becomes a report

```mermaid
flowchart TD
    DB["Project 1 SQLite · read-only"] --> Rules["Apply the three flag rules"]
    Rules --> Pending["Select pending invoice ID and flag pairs"]
    State["Project 3 completion table"] --> Pending
    Pending --> Request["Build request from facts, rule, prompt and schema"]
    Tuning["Selected evaluation cases"] --> Request
    Request --> Lookup{"Saved reply?"}
    Lookup -->|Yes| Validate["Validate JSON and report fields"]
    Lookup -->|No| API["Call Gemini with limited retry"]
    API --> Validate
    Validate -->|Reporting| Draft["Check flag and save draft"]
    Draft --> State
    Validate -->|Evaluation| Score["Score against references and review judgments"]
```

The 1,000 source invoices produced **115 invoice-and-flag pairs across 111 distinct invoices**. An invoice can qualify for more than one report.

| Flag | Rule in this dataset | Matches |
| --- | --- | ---: |
| Low rating | Recorded rating below 4.5. Eight missing ratings skip this rule. | 84 |
| High total | Invoice amount at or above 9,518,250 stored units, equivalent to 951.8250 in currency units. | 10 |
| Recovered total | Project 1 marked the invoice total as reconstructed (`total_recovered = 1`). | 21 |

## Run locally

Use the project root as the working directory in Ubuntu or WSL. The verified environment used Python 3.14.4. For a fresh virtual environment, install the test dependencies and the runtime packages used by the scripts:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt google-genai==3.6.1 python-dotenv==1.2.4 jsonschema==4.26.0
```

**Run the tests offline.** The suite uses local examples, fake replies, temporary databases, and one saved practice response. Keep the supplied practice cache in `data/` for the missing-report test.

```bash
.venv/bin/python -m pytest -q tests/
```

**Preview pending reports.** The reporting script expects the Project 1 database at `~/projects/lab-data-pipeline/data/clean/retail_sales.db` and a separate Project 3 completion table. If setting up a fresh state database, use the initialization command in the [architecture notes](docs/architecture.md#processing-state). Preview up to two pending pairs:

```bash
.venv/bin/python src/run_reports.py --dry-run --limit 2
```

**Generate a draft.** Set `GEMINI_API_KEY` in a local `.env` file for cache misses. The project ignores this file in Git. The following command processes at most one pending pair and can make a live API call. A successful run writes `data/reports/<invoice_id>_<flag_type>.json` and records completion in `data/processing_state.sqlite`.

```bash
.venv/bin/python src/run_reports.py --limit 1
```

**Replay the baseline evaluation offline.** This scores the six tuning cases from the saved v1 run. The run ID identifies the original outcomes, including the missing report.

```bash
.venv/bin/python src/source_tuning.py --run-id 312f9be190924b928e62eb98374d2720
```

## Prompt experiments

The evaluation set has **18 cases**. Six tuning cases cover five invoice IDs, and twelve held-out cases cover twelve other IDs. Each flag appears twice in tuning and four times in the held-out set. Expected answers stay with the scorer.

| Prompt | Change | Valid format | Passed every check | New API attempts | Known new tokens |
| --- | --- | ---: | ---: | ---: | ---: |
| v1 | Baseline instructions and report schema | 5/6 | 1/6 (16.7%) | 5 | 1,468 |
| v2 | Defined the recovery marker as a yes/no data-cleaning flag | 4/6 | 0/6 (0%) | 8 | 1,015 |
| v3 | Added the monetary scale for the amount and cutoff | 6/6 | 0/6 (0%) | 6 | 3,330 |

The table uses one six-case run per version. Known token totals can be incomplete when a request fails. V1 was frozen for the held-out evaluation. V3 was a later tuning experiment. It produced six well-formed reports, but some still speculated about causes, and the scorer missed correctly expressed evidence under unfamiliar field names. The project retained v1. [Experiment details and replay IDs](docs/architecture.md#prompt-comparison)

## Held-out results and cost

| Check | Passed | Scope |
| --- | ---: | --- |
| Valid JSON and schema | 11/12 | All expected cases |
| Correct flag | 11/11 | Reviewed reports |
| Recorded evidence and rule | 3/11 | Reviewed reports |
| Supported explanation | 2/11 | Reviewed reports |
| Reasonable next step | 4/11 | Reviewed reports |
| **Every required check** | **1/12** | **All expected cases, including a timeout failure** |

For example, some high-total reports treated a monetary amount as an item count. Some recovery reports interpreted a data-cleaning marker as money credited to a balance. The scorer also rejected a correct rating comparison because the response used an unexpected evidence key. These twelve deliberately selected cases expose concrete failure modes. They provide limited evidence about quality on other invoices. [Case-by-case held-out results](evals/held_out_results.json)

**Estimated held-out model cost was $0 on the project's confirmed free tier.** Across three executions the logs recorded 16 new API attempts and 5,860 known tokens from saved generated replies (4,032 input and 1,828 output). Usage for failed or interrupted requests is unknown, and actual billing was unverified. The score uses the first logged outcome for each pair. The usage figures include a later reply excluded from the score. [Recorded usage and evaluation conditions](evals/held_out_results.json)

For the design decisions, scoring limitations, and scheduled preview, see the [architecture notes](docs/architecture.md).
