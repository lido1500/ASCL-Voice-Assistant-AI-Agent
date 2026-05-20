# ASCL Evaluation Summary

- **Model tag:** `ablation_verifier_v3_7b_t085`
- **Timestamp (UTC):** 20260425-193125
- **Total queries:** 90

## Correctness

| Metric | Value |
|---|---|
| Overall correct | 67/90 = 74.4% |
| Language adherence (in-scope only) | 57/60 = 95.0% |
| OOS refusal recall | 29/30 = 96.7% |
| Mean keyword hit rate (in-scope) | 60.6% |

## Latency (ms)

| Stat | Value |
|---|---|
| Mean | 4622 |
| p50 | 5182 |
| p95 | 8839 |

## Drift distribution (in-scope queries only)

| Drift mode | Count |
|---|---|
| none | 47 |
| pure | 2 |
| hedging | 1 |
| translation | 0 |
| other | 0 |

See `results.csv` for per-query data.

## Judge results (LLM-as-judge, model=qwen2.5:3b)

| Metric | Value |
|---|---|
| Hallucination rate (in-scope) | 10/60 = 16.7% |
| Mean completeness | 56.0% |
