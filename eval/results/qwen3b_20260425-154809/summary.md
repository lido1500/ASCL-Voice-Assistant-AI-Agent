# ASCL Evaluation Summary

- **Model tag:** `qwen3b`
- **Timestamp (UTC):** 20260425-154809
- **Total queries:** 80

## Correctness

| Metric | Value |
|---|---|
| Overall correct | 63/80 = 78.8% |
| Language adherence (in-scope only) | 48/50 = 96.0% |
| OOS refusal recall | 27/30 = 90.0% |
| Mean keyword hit rate (in-scope) | 59.8% |

## Latency (ms)

| Stat | Value |
|---|---|
| Mean | 1536 |
| p50 | 1500 |
| p95 | 2937 |

## Drift distribution (in-scope queries only)

| Drift mode | Count |
|---|---|
| none | 48 |
| pure | 1 |
| hedging | 0 |
| translation | 1 |
| other | 0 |

See `results.csv` for per-query data.

## Power & Thermal (tegrastats, 1s interval)

| Metric | Value |
|---|---|
| VDD total | (no samples) |
| CPU utilization (mean/peak) | 7 / 37 % |
| CPU temperature (mean/peak) | 60 / 62 degC |

## Judge results (LLM-as-judge, model=qwen2.5:3b)

| Metric | Value |
|---|---|
| Hallucination rate (in-scope) | 5/50 = 10.0% |
| Mean completeness | 60.0% |
