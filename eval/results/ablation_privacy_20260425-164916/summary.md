# ASCL Evaluation Summary

- **Model tag:** `ablation_privacy`
- **Timestamp (UTC):** 20260425-164916
- **Total queries:** 90

## Correctness

| Metric | Value |
|---|---|
| Overall correct | 66/90 = 73.3% |
| Language adherence (in-scope only) | 57/60 = 95.0% |
| OOS refusal recall | 26/30 = 86.7% |
| Mean keyword hit rate (in-scope) | 63.1% |

## Latency (ms)

| Stat | Value |
|---|---|
| Mean | 2442 |
| p50 | 2645 |
| p95 | 4718 |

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
| Hallucination rate (in-scope) | 9/60 = 15.0% |
| Mean completeness | 57.2% |
