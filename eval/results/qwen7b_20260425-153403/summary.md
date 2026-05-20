# ASCL Evaluation Summary

- **Model tag:** `qwen7b`
- **Timestamp (UTC):** 20260425-153403
- **Total queries:** 80

## Correctness

| Metric | Value |
|---|---|
| Overall correct | 69/80 = 86.2% |
| Language adherence (in-scope only) | 47/50 = 94.0% |
| OOS refusal recall | 29/30 = 96.7% |
| Mean keyword hit rate (in-scope) | 63.0% |

## Latency (ms)

| Stat | Value |
|---|---|
| Mean | 2480 |
| p50 | 2519 |
| p95 | 4687 |

## Drift distribution (in-scope queries only)

| Drift mode | Count |
|---|---|
| none | 47 |
| pure | 2 |
| hedging | 1 |
| translation | 0 |
| other | 0 |

See `results.csv` for per-query data.

## Power & Thermal (tegrastats, 1s interval)

| Metric | Value |
|---|---|
| VDD total | (no samples) |
| CPU utilization (mean/peak) | 3 / 18 % |
| CPU temperature (mean/peak) | 57 / 61 degC |

## Judge results (LLM-as-judge, model=qwen2.5:3b)

| Metric | Value |
|---|---|
| Hallucination rate (in-scope) | 3/50 = 6.0% |
| Mean completeness | 64.9% |
