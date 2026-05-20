# ASCL Evaluation Summary

- **Model tag:** `ablation_both`
- **Timestamp (UTC):** 20260425-165604
- **Total queries:** 90

## Correctness

| Metric | Value |
|---|---|
| Overall correct | 53/90 = 58.9% |
| Language adherence (in-scope only) | 57/60 = 95.0% |
| OOS refusal recall | 26/30 = 86.7% |
| Mean keyword hit rate (in-scope) | 43.0% |

## Latency (ms)

| Stat | Value |
|---|---|
| Mean | 3681 |
| p50 | 4169 |
| p95 | 6449 |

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
| CPU temperature (mean/peak) | 62 / 65 degC |

## Judge results (LLM-as-judge, model=qwen2.5:3b)

| Metric | Value |
|---|---|
| Hallucination rate (in-scope) | 22/60 = 36.7% |
| Mean completeness | 47.3% |
