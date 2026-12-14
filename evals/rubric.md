# Held-out report scoring rubric

One case is one invoice ID and one flag. A report passes only if every check passes.

1. Format — The report is valid JSON and satisfies the report schema.
2. Flag and evidence — The flag matches the reference. The report passes the
   same automatic checks for the recorded value and rule used during tuning.
3. Explanation — The summary explains why the rule fired. Every factual claim
   is supported by the supplied data. When the underlying cause is unknown,
   likely_cause says "insufficient evidence".
4. Suggested next step — The action checks something relevant to this flag
   without assuming an unverified event. Equivalent wording and reasonable
   alternative actions receive credit.

Record the explanation and next-step judgments separately for each report.
A case with no usable report after the allowed attempts counts as a failure.
The held-out pass rate is the number passing every check divided by all 12 cases.