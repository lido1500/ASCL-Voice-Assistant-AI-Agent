# ASCL Evaluation Summary

- **Model tag:** `qwen7b`
- **Timestamp (UTC):** 20260425-151641
- **Total queries:** 80

## Correctness

| Metric | Value |
|---|---|
| Overall correct | 68/80 = 85.0% |
| Language adherence (in-scope only) | 47/50 = 94.0% |
| OOS refusal recall | 29/30 = 96.7% |
| Mean keyword hit rate (in-scope) | 62.5% |

## Latency (ms)

| Stat | Value |
|---|---|
| Mean | 2458 |
| p50 | 2439 |
| p95 | 4828 |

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
| CPU temperature (mean/peak) | 55 / 59 degC |

## Judge results (LLM-as-judge, model=qwen2.5:3b)

| Metric | Value |
|---|---|
| Hallucination rate (in-scope) | 3/50 = 6.0% |
| Mean completeness | 65.8% |
