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
# Section 3 — Semi-Automated Evaluation-Driven Development

## 3.1 Limitations

The proposed improvements to prompt engineering and API reliability require a systematic way to determine whether each modification improves report quality.

The project already follows the principles of Evaluation-Driven Development (EDD), an approach in which evaluation results guide subsequent development decisions [9]. As demonstrated in Table 2, each prompt version was evaluated against the same six tuning cases to identify recurring failures.

However, repeated evaluation and experiment comparison still require manual coordination. Additionally, all five recorded baseline judgments lack a run identifier. Because the existing scorer accepts judgments without this identifier, a subsequent evaluation of the same prompt version could reuse an earlier judgment, potentially affecting the validity of the results.

These limitations become increasingly important as the number of experiments grows.

## 3.2 Possible Solutions

The evaluation workflow can be improved through different levels of automation. Table 6 compares three approaches according to their responsibilities, resource requirements and limitations.

### Table 6. Comparison of evaluation-driven development approaches

| Method | Advantages | Limitations |
|---|---|---|
| **A. Manual EDD** | Provides direct control over failure analysis and prompt revisions. | Requires manual coordination of repeated runs and experiment comparisons. |
| **B. Semi-automated EDD** | Automates repeated execution, scoring and experiment comparison while preserving human judgment. | Requires continued human review of explanations and suggested actions. |
| **C. Automatic Prompt Optimization (APO)** | Generates and evaluates alternative prompts automatically. | Introduces additional computational costs, implementation complexity and potential overfitting. |

Pryzant et al. [10] demonstrated that automatic prompt optimization can improve performance by generating and evaluating alternative instructions. However, its effectiveness depends on the evaluation objective and available development data. With only six tuning cases, repeatedly optimizing against the same examples could favor improvements that fail to generalize to unfamiliar invoices.

## 3.3 Proposed Approach

We propose **Method B — Semi-Automated Evaluation-Driven Development** because it provides a practical balance between evaluation consistency, API usage and human oversight.

The proposed approach follows the principles of **human-in-the-loop evaluation**, in which automated measurements complement human judgment. OpenAI's evaluation guidelines recommend automating measurable criteria while retaining human feedback to maintain alignment with the intended evaluation objectives [9].

Python would continue to evaluate JSON validity, flag accuracy and supporting evidence. A human reviewer would assess whether each explanation is supported by the supplied invoice data and whether the suggested action is appropriate. For example, Python can verify that a customer rating falls below the required threshold, while the reviewer determines whether Gemini introduces unsupported assumptions about the customer's experience.

To preserve evaluation integrity, each judgment would be associated with its exact run identifier, invoice identifier and flag type. Reports awaiting review would remain unscored until the required judgments are recorded. Missing reports would continue to count as failures.

The workflow would then automate three consecutive evaluation runs using the same configuration and six tuning cases, generating fresh responses without reusing cached reports. This consistency requirement is motivated by the work of Yao et al. [11], who introduced the *pass^k* metric to evaluate whether AI systems succeed across repeated trials.

Following human review, Python would automatically compare experiment results, calculate individual evaluation scores and summarize recurring failures. These findings would guide subsequent prompt revisions, while the developer would retain responsibility for deciding which modifications to implement.

Although achieving **6/6 across three consecutive runs** would demonstrate consistency on the tuning cases, it would provide limited evidence about performance on unfamiliar invoices. Section 4 will therefore examine independent validation and documentation of the proposed improvements.

---
# Section 4 — Independent Validation and Documentation

## 4.1 Limitations

The proposed evaluation workflow in Section 3 aims to establish whether the improved system can consistently pass all six tuning cases. However, repeated success on these cases provides limited evidence of how the system performs on unfamiliar invoices.

The original project contains 18 evaluation cases, divided into six tuning cases and twelve held-out cases. During the original [held-out evaluation](evals/held_out_results.json), prompt v1 achieved an overall pass rate of **1/12 (8.3%)**. The results revealed additional weaknesses in evidence formatting, factual interpretation and suggested actions.

Since these outcomes have already been examined, using the same cases to validate subsequent improvements could introduce evaluation bias. Dwork et al. [12] demonstrated that repeatedly using holdout data to guide development decisions can lead to overfitting and unreliable estimates of generalization.

An independent evaluation is therefore necessary to determine whether the proposed improvements remain effective on previously unseen invoices.

## 4.2 Possible Solutions

Several validation strategies could be used to assess the improved system. Table 7 compares their advantages and limitations.

### Table 7. Comparison of validation strategies

| Method | Advantages | Limitations |
|---|---|---|
| **A. Repeated tuning evaluation** | Measures response consistency across multiple executions. | Provides limited evidence of performance on unfamiliar invoices. |
| **B. Re-evaluation of the original held-out cases** | Determines whether previously identified failures have been resolved. | Previous exposure to the evaluation results limits independence. |
| **C. Independent evaluation using unseen invoices** | Provides a fresh assessment of the system's ability to generalize. | Requires additional evaluation cases, reference answers and API requests. |

Although the first two methods remain useful for monitoring consistency and identifying recurring failures, an independent evaluation provides stronger evidence of performance beyond the cases examined during development.

## 4.3 Proposed Approach

We propose **Method C — Independent Evaluation Using Unseen Invoices** to assess whether the improvements introduced in Sections 1–3 generalize to unfamiliar data.

The proposed approach would begin by identifying invoices that have never been used during prompt development, demonstrations, tuning or previous evaluations. Cases would be separated according to invoice ID to prevent different flags from the same invoice appearing across development and validation datasets. This follows the principle of grouped data separation described in the scikit-learn documentation [13].

The availability of eligible invoices would be assessed before determining the final sample size. This is particularly important for high-total invoices, where the original selection criteria identified only ten qualifying records. Six of these records have already appeared in the tuning and held-out datasets, leaving at most four eligible invoices before further exclusions.

To minimize selection bias, the number of cases per flag would be established in advance, and eligible invoices would be randomly selected using a recorded random seed. The evaluation would aim to cover all three flag types while documenting any limitations in available data.

Before generating reports, the expected answers and supporting evidence would be established independently. The selected prompt, Gemini model, generation settings, retry policy, report schema and evaluation rubric would then be frozen to prevent changes from influencing the final results.

The system would undergo a single independent evaluation using fresh API responses. Each report would be assessed against the existing five evaluation criteria, combining automated validation with human judgment. Cases that fail to produce a usable report after the permitted retry attempts would remain in the evaluation denominator and count as failures.

The primary performance metric would be calculated as follows.

$$
\text{Held-out Report Pass Rate} =
\frac{\text{Cases Passing All Required Checks}}
{\text{Total Held-out Cases}}
\times 100\%
$$

To support transparency and reproducibility, the evaluation results would be documented alongside the experimental configuration, individual failure patterns and resource consumption. Mitchell et al. [14] proposed standardized model documentation as a means of communicating evaluation procedures, performance characteristics and limitations.

Following these principles, Table 8 summarizes the information that would be recorded after implementation and independent validation.

### Table 8. Proposed evaluation documentation

| Category | Information to be documented |
|---|---|
| **Evaluation dataset** | Number of tuning and held-out cases, invoice selection criteria and flag distribution. |
| **Experimental configuration** | Prompt version, Gemini model, generation settings, retry policy and evaluation rubric. |
| **Tuning performance** | Individual results across three consecutive runs and consistency of passing cases. |
| **Independent validation** | Overall held-out pass rate, passed cases against total cases and results for each flag type. |
| **Failure analysis** | Formatting errors, incorrect evidence, unsupported explanations, inappropriate actions and missing reports. |
| **Resource consumption** | API attempts, retries, cache hits, token usage, execution time and estimated cost. |
| **Reproducibility** | Run identifiers, versioned prompts, evaluation references and recorded reviewer judgments. |
| **Limitations** | Sample size, dataset coverage, evaluation bias and remaining system weaknesses. |

The original evaluation results would remain available as a historical baseline. The updated results would be recorded separately in `README.md`, `docs/experiments.md` and `docs/architecture.md`, allowing readers to distinguish the original implementation from subsequent improvements.

Ultimately, achieving **6/6 passing tuning cases across three consecutive runs** would demonstrate consistency under the selected evaluation conditions. Independent validation would provide further evidence of whether these improvements extend to unfamiliar invoices. Any conclusions would remain limited to the size, coverage and characteristics of the evaluated dataset.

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

[9] OpenAI, “[Evaluation best practices](https://developers.openai.com/api/docs/guides/evaluation-best-practices),” *OpenAI API Documentation*, accessed Dec. 30, 2026.

[10] R. Pryzant, D. Iter, J. Li, Y. Lee, C. Zhu, and M. Zeng, “[Automatic prompt optimization with ‘gradient descent’ and beam search](https://aclanthology.org/2023.emnlp-main.494/),” in *Proc. Conf. Empirical Methods in Natural Language Processing (EMNLP)*, Singapore, 2023, pp. 7957–7968.

[11] S. Yao, N. Shinn, P. Razavi, and K. Narasimhan, “[τ-bench: A benchmark for tool-agent-user interaction in real-world domains](https://arxiv.org/abs/2406.12045),” in *Proc. Int. Conf. Learning Representations (ICLR)*, 2025.

[12] C. Dwork, V. Feldman, M. Hardt, T. Pitassi, O. Reingold, and A. Roth, “[Generalization in adaptive data analysis and holdout reuse](https://proceedings.neurips.cc/paper_files/paper/2015/hash/bad5f33780c42f2588878a9d07405083-Abstract.html),” in *Advances in Neural Information Processing Systems*, vol. 28, 2015.

[13] Scikit-learn Developers, “[Cross-validation: Evaluating estimator performance — Cross-validation iterators for grouped data](https://scikit-learn.org/stable/modules/cross_validation.html#cross-validation-iterators-for-grouped-data),” *Scikit-learn Documentation*, accessed Dec. 30, 2026.

[14] M. Mitchell et al., “[Model cards for model reporting](https://arxiv.org/abs/1810.03993),” in *Proc. Conf. Fairness, Accountability, and Transparency (FAT\*)*, Atlanta, GA, USA, 2019, pp. 220–229.
