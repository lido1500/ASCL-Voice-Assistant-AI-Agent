# ASCL Evaluation Summary

- **Model tag:** `aya8b`
- **Timestamp (UTC):** 20260425-154032
- **Total queries:** 80

## Correctness

| Metric | Value |
|---|---|
| Overall correct | 68/80 = 85.0% |
| Language adherence (in-scope only) | 45/50 = 90.0% |
| OOS refusal recall | 28/30 = 93.3% |
| Mean keyword hit rate (in-scope) | 67.0% |

## Latency (ms)

| Stat | Value |
|---|---|
| Mean | 3778 |
| p50 | 3180 |
| p95 | 9225 |

## Drift distribution (in-scope queries only)

| Drift mode | Count |
|---|---|
| none | 45 |
| pure | 2 |
| hedging | 1 |
| translation | 2 |
| other | 0 |

See `results.csv` for per-query data.

## Power & Thermal (tegrastats, 1s interval)

| Metric | Value |
|---|---|
| VDD total | (no samples) |
| CPU utilization (mean/peak) | 2 / 13 % |
| CPU temperature (mean/peak) | 61 / 64 degC |

## Judge results (LLM-as-judge, model=qwen2.5:3b)

| Metric | Value |
|---|---|
| Hallucination rate (in-scope) | 4/50 = 8.0% |
| Mean completeness | 65.7% |
