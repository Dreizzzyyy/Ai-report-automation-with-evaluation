# The Problem

All 13 workflow tests passed, yet only **1 of 6 tuning cases** passed the [baseline evaluation](docs/experiments.md). A retail analyst needed each report to explain why Python flagged an invoice and suggest a follow-up check supported by the evidence.

## Choosing a Gemini model

Python had already applied the rules, leaving Gemini to explain one flag at a time. We chose **Gemini 3.1 Flash-Lite** because it suited this narrow task and its free tier fit our budget. [Table 1](#table-1-gemini-models-and-their-intended-uses) compares three models by intended use. We tested only Flash-Lite.

### Table 1. Gemini models and their intended uses

| Model | Intended use |
|---|---|
| [Gemini 3.1 Flash-Lite](https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite) | Fast processing of routine tasks at scale |
| [Gemini 3.8 Flash](https://ai.google.dev/gemini-api/docs/models/gemini-3.8-flash) | Complex business workflows that require fast responses |
| [Gemini 3.1 Pro Preview](https://ai.google.dev/gemini-api/docs/models/gemini-3.1-pro-preview) | Multi-step tasks that require precise tool use |

## Where the reports failed

Flash-Lite sometimes added claims the invoice could not support. In the [baseline reports](evals/tuning_judgments_v1.json), it linked a 4.4 rating to poor vendor performance and described a reconstructed invoice total as a payment. Both were **hallucinations**. The records showed why the rules fired but gave no evidence of either event.

To address the payment error, [v2](prompts/v2.txt) clarified that the recovery marker means the pipeline reconstructed the invoice total. [Version 3](prompts/v3.txt) also specified that the database stores monetary amounts multiplied by 10,000. [Table 2](#table-2-tuning-cases-that-passed-each-evaluation-check) compares the [three prompt versions](docs/architecture.md#prompt-comparison) on the same six cases. An overall pass required all five checks.

### Table 2. Tuning cases that passed each evaluation check

| Evaluation check | v1 | v2 | v3 |
|---|---:|---:|---:|
| Valid format | 5/6 | 4/6 | 6/6 |
| Correct flag | 5/6 | 4/6 | 6/6 |
| Correct evidence | 2/6 | 2/6 | 1/6 |
| Supported explanation | 1/6 | 0/6 | 2/6 |
| Reasonable action | 1/6 | 2/6 | 4/6 |
| **Overall** | **1/6** | **0/6** | **0/6** |

Repeated API errors left one case in v1 and two in v2 without a report. All three counted as failures.

With v3, Gemini returned six reports. All six identified the correct flag, yet only one passed the evidence check. Comparing the [saved reports](tests/fixtures/tuning_reports.json) with the [scorer](src/source_tuning.py) revealed a **false negative**. For invoice `131-15-8856`, Gemini correctly reported that 4.0 was below 4.5. The scorer missed that comparison because it expected different field names and a single rule string, as [Table 3](#table-3-rating-evidence-for-invoice-131-15-8856) shows.

### Table 3. Rating evidence for invoice 131-15-8856

| Evidence | One format the scorer accepts | What Gemini returned in v3 |
|---|---|---|
| Rating | `recorded_value: 4.0` | `recorded_rating: 4.0` |
| Rule | `triggered_rule: "rating < 4.5"` | `rule_operator: "<"` and `rule_cutoff: 4.5` |

The [reviewer](evals/tuning_judgments_v3.json) accepted the explanation and follow-up, but the failed evidence check kept the report from passing.

Together, these findings point to three problems — unsupported claims, incorrect rejections and missing reports after API errors. **Section 1** will explore whether clearer instructions could help Gemini limit its claims to the facts and present those facts in a format the scorer recognizes.

# The Goal

For retail analysts to rely on automated invoice reports, each report must accurately explain why an invoice was flagged, support its conclusions with available evidence and recommend an appropriate next step.

To address the limitations identified in Tables 2 and 3, this project aims to explore and evaluate possible solutions for improving report accuracy, evaluation consistency and system reliability. The proposed improvements aim to achieve **6/6 passing tuning cases (100%) across three consecutive runs**, while preserving the existing evaluation criteria.

The following sections will examine each limitation, compare potential solutions and present the theoretical justification for the selected approach. Implementation and further evaluation will be necessary to determine whether these proposed improvements achieve the intended results.
