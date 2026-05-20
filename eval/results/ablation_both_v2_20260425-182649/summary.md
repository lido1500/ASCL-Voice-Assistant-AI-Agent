# ASCL Evaluation Summary

- **Model tag:** `ablation_both_v2`
- **Timestamp (UTC):** 20260425-182649
- **Total queries:** 90

## Correctness

| Metric | Value |
|---|---|
| Overall correct | 59/90 = 65.6% |
| Language adherence (in-scope only) | 57/60 = 95.0% |
| OOS refusal recall | 26/30 = 86.7% |
| Mean keyword hit rate (in-scope) | 52.0% |

## Latency (ms)

| Stat | Value |
|---|---|
| Mean | 3566 |
| p50 | 3730 |
| p95 | 7376 |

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
| Hallucination rate (in-scope) | 18/60 = 30.0% |
| Mean completeness | 50.5% |
