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

# Section 1 — Prompt Engineering

## 1.1 Limitations

As shown in Table 2, prompt v3 correctly identified all six invoice flags. However, only one report passed the evidence check, and only two provided supported explanations.

These failures revealed two distinct limitations. Gemini sometimes inferred causes that the invoice data could not establish. In other cases, it presented accurate evidence using field names the evaluator could not recognize, as illustrated in Table 3.

Addressing both limitations requires clearer instructions about what Gemini can conclude and how it should present the supporting evidence.

## 1.2 Possible Solutions

Several prompting approaches could address these limitations. Table 4 compares their advantages and trade-offs.

### Table 4. Comparison of prompt improvement methods

| Method | Advantages | Limitations |
|---|---|---|
| **A. Structured, evidence-grounded prompting** | Defines business rules, evidence requirements and reasoning boundaries. | Instruction compliance is not guaranteed. |
| **B. Few-shot prompting** | Demonstrates expected behavior through example reports. | Increases token usage and may encourage overfitting to examples. |
| **C. Stricter JSON schema** | Enforces required fields and data types. | Cannot guarantee factual accuracy or supported reasoning. |

Google's prompt design guide discusses explicit instructions and few-shot examples [1], while its structured output documentation explains why schema-compliant responses still require semantic validation [2].

## 1.3 Proposed Approach

We propose **Method A — Structured, Evidence-Grounded Prompting** because it directly addresses the unsupported conclusions and evidence formatting inconsistencies identified in Tables 2 and 3. Although few-shot prompting can demonstrate expected behavior [1], it introduces additional tokens and potential overfitting. A stricter JSON schema can enforce structural consistency, but it cannot guarantee factual accuracy [2].

The proposed approach combines five prompting techniques. First, **explicit business definitions** clarify the meaning of invoice fields, monetary units and rule thresholds, following Google's recommendations for reducing ambiguity in prompts [1]. Second, **grounding** restricts Gemini's factual claims to the supplied invoice data. Zhou et al. [3] demonstrated that carefully designed prompts can improve a model's faithfulness to its supplied context. Third, **evidence formatting** specifies the required field names and data types to maintain compatibility with the existing evaluator [2].

To further reduce unsupported conclusions, **causal constraints** would require Gemini to report `insufficient evidence` whenever the invoice data cannot establish an underlying cause. This choice is motivated by Joren et al. [4], who found that language models frequently generated incorrect answers when the available context was insufficient. Finally, **flag-specific instructions** would separate the requirements for each invoice flag into simpler, clearly defined tasks. Mishra et al. [5] demonstrated that restructuring complex instructions can improve language model performance across multiple tasks.

Together, these techniques aim to improve factual accuracy and evaluation consistency while preserving the existing model, report schema and evaluation criteria. Their effectiveness would be evaluated across three consecutive runs using the same six tuning cases.

While prompt engineering addresses report quality, successful report generation also depends on API availability. Section 2 will examine how automatic retry mechanisms can improve reliability during temporary API failures.

---
# Section 2 — API Reliability

## 2.1 Limitations

Improving prompt quality addresses the accuracy of generated reports. However, the evaluation also depends on whether Gemini successfully returns a response.

As discussed in The Problem, a report must satisfy all five evaluation checks to pass. During the earlier prompt evaluations, API failures left one case in v1 and two cases in v2 without a report. Each missing report counted as a failure regardless of prompt quality.

The existing retry mechanism allows two request attempts and handles selected HTTP errors. However, it immediately retries eligible requests without considering the server's recommended waiting period. It also excludes HTTP 429 (Too Many Requests), which can occur when API rate limits are exceeded.

This limitation became apparent during Experiment 1. An HTTP 503 (Service Unavailable) error recovered automatically, while an HTTP 429 error required manual intervention.

## 2.2 Possible Solutions

Several retry strategies could improve API reliability while controlling additional requests and execution time. Table 5 compares three approaches.

### Table 5. Comparison of API retry strategies

| Method | Advantages | Limitations |
|---|---|---|
| **A. Fixed-delay retry** | Simple to implement and predictable. | A fixed waiting period may be insufficient or unnecessarily long. |
| **B. Exponential backoff with jitter** | Gradually increases waiting periods and reduces simultaneous retries. | Multiple attempts can increase execution time and API usage. |
| **C. Single retry with server-provided delays** | Adapts to server instructions while limiting additional requests. | A single retry may be insufficient during prolonged service interruptions. |

Google recommends retrying temporary API failures with appropriate delays, randomized waiting periods and a maximum retry limit [6]. The appropriate strategy depends on the application's reliability requirements and resource constraints.

## 2.3 Proposed Approach

We propose **Method C — Single Retry with Server-Provided Delays** because it addresses the observed rate-limit failure while preserving the existing two-attempt limit.

The proposed mechanism would first determine whether an API error is eligible for another attempt. Potentially temporary errors, including HTTP 408, 429, 500, 502, 503 and 504, would qualify for consideration. Errors indicating invalid credentials or an exhausted daily quota would stop further requests.

For eligible errors, the system would inspect the `Retry-After` HTTP header and Google's `retryDelay` response field. Both mechanisms communicate how long a client should wait before submitting another request [7], [8]. When both values are available, the system would select the longer waiting period.

If the server provides no usable delay, the proposed implementation would wait 60 seconds for HTTP 429 and two seconds for other eligible errors. It would also introduce a small randomized delay of 0.1–0.9 seconds, known as *jitter*, to reduce the likelihood of simultaneous retries [6]. Server-requested delays exceeding 120 seconds would stop the retry.

These numerical thresholds reflect the configuration tested in Experiment 2. Their suitability for larger workloads requires further evaluation.

The preliminary experiment verified the retry mechanism through 14 offline checks repeated three times. Additional simulations confirmed that all six cases correctly initiated a second request following a simulated HTTP 429 response. All 18 live requests succeeded on their first attempt, leaving recovery from real API failures unverified.

Any report that remains unavailable after the permitted attempts would continue to count as a failure under the existing evaluation criteria.

Having examined potential improvements to prompt quality and API reliability, the next consideration is how the project identifies failures and evaluates future changes. Section 3 will examine the role of Evaluation-Driven Development (EDD) in supporting this process.

---

## References

[1] Google, “[Prompt design strategies](https://ai.google.dev/gemini-api/docs/prompting-strategies),” *Gemini API Documentation*, accessed Dec. 30, 2026.

[2] Google, “[Structured outputs](https://ai.google.dev/gemini-api/docs/structured-output),” *Gemini API Documentation*, accessed Dec. 30, 2026.

[3] W. Zhou, S. Zhang, H. Poon, and M. Chen, “[Context-faithful prompting for large language models](https://aclanthology.org/2023.findings-emnlp.968/),” in *Findings of the Association for Computational Linguistics: EMNLP 2023*, Singapore, 2023, pp. 14544–14556.

[4] H. Joren, J. Zhang, C.-S. Ferng, D.-C. Juan, A. Taly, and C. Rashtchian, “[Sufficient context: A new lens on retrieval augmented generation systems](https://research.google/pubs/sufficient-context-a-new-lens-on-retrieval-augmented-generation-systems-2/),” in *Proc. Int. Conf. Learning Representations (ICLR)*, 2025.

[5] S. Mishra, D. Khashabi, C. Baral, Y. Choi, and H. Hajishirzi, “[Reframing instructional prompts to GPTk’s language](https://aclanthology.org/2022.findings-acl.50/),” in *Findings of the Association for Computational Linguistics: ACL 2022*, Dublin, Ireland, 2022, pp. 589–612.

[6] Google, “[Troubleshooting guide — Retry strategy](https://ai.google.dev/gemini-api/docs/troubleshooting#retry-strategy),” *Gemini API Documentation*, accessed Dec. 30, 2026.

[7] R. Fielding, M. Nottingham, and J. Reschke, Eds., “[HTTP semantics](https://www.rfc-editor.org/rfc/rfc9110.html#section-10.2.3),” Internet Engineering Task Force, RFC 9110, sec. 10.2.3, Jun. 2022.

[8] Google, “[RetryInfo — Google RPC error details](https://github.com/googleapis/googleapis/blob/master/google/rpc/error_details.proto#L77-L89),” *Google APIs*, accessed Dec. 30, 2026.
