# ASCL Evaluation Summary

- **Model tag:** `ablation_verifier_v3_3b_t085`
- **Timestamp (UTC):** 20260425-191037
- **Total queries:** 90

## Correctness

| Metric | Value |
|---|---|
| Overall correct | 51/90 = 56.7% |
| Language adherence (in-scope only) | 57/60 = 95.0% |
| OOS refusal recall | 29/30 = 96.7% |
| Mean keyword hit rate (in-scope) | 35.6% |

## Latency (ms)

| Stat | Value |
|---|---|
| Mean | 3921 |
| p50 | 4002 |
| p95 | 7064 |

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
| Hallucination rate (in-scope) | 29/60 = 48.3% |
| Mean completeness | 41.9% |
