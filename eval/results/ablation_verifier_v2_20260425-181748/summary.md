# ASCL Evaluation Summary

- **Model tag:** `ablation_verifier_v2`
- **Timestamp (UTC):** 20260425-181748
- **Total queries:** 90

## Correctness

| Metric | Value |
|---|---|
| Overall correct | 61/90 = 67.8% |
| Language adherence (in-scope only) | 57/60 = 95.0% |
| OOS refusal recall | 29/30 = 96.7% |
| Mean keyword hit rate (in-scope) | 47.6% |

## Latency (ms)

| Stat | Value |
|---|---|
| Mean | 3937 |
| p50 | 3944 |
| p95 | 7562 |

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
| Hallucination rate (in-scope) | 20/60 = 33.3% |
| Mean completeness | 48.7% |
