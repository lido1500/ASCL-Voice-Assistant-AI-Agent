# ASCL Evaluation Summary

- **Model tag:** `ablation_verifier_v3_7b_t095`
- **Timestamp (UTC):** 20260425-192030
- **Total queries:** 90

## Correctness

| Metric | Value |
|---|---|
| Overall correct | 68/90 = 75.6% |
| Language adherence (in-scope only) | 57/60 = 95.0% |
| OOS refusal recall | 29/30 = 96.7% |
| Mean keyword hit rate (in-scope) | 61.5% |

## Latency (ms)

| Stat | Value |
|---|---|
| Mean | 4613 |
| p50 | 5179 |
| p95 | 9009 |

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
| Hallucination rate (in-scope) | 12/60 = 20.0% |
| Mean completeness | 56.5% |
