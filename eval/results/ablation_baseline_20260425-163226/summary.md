# ASCL Evaluation Summary

- **Model tag:** `ablation_baseline`
- **Timestamp (UTC):** 20260425-163226
- **Total queries:** 90

## Correctness

| Metric | Value |
|---|---|
| Overall correct | 68/90 = 75.6% |
| Language adherence (in-scope only) | 57/60 = 95.0% |
| OOS refusal recall | 29/30 = 96.7% |
| Mean keyword hit rate (in-scope) | 62.3% |

## Latency (ms)

| Stat | Value |
|---|---|
| Mean | 2825 |
| p50 | 2810 |
| p95 | 5296 |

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
| CPU utilization (mean/peak) | 10 / 35 % |
| CPU temperature (mean/peak) | 57 / 62 degC |

## Judge results (LLM-as-judge, model=qwen2.5:3b)

| Metric | Value |
|---|---|
| Hallucination rate (in-scope) | 8/60 = 13.3% |
| Mean completeness | 56.3% |
