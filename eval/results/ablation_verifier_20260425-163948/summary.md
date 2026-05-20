# ASCL Evaluation Summary

- **Model tag:** `ablation_verifier`
- **Timestamp (UTC):** 20260425-163948
- **Total queries:** 90

## Correctness

| Metric | Value |
|---|---|
| Overall correct | 57/90 = 63.3% |
| Language adherence (in-scope only) | 57/60 = 95.0% |
| OOS refusal recall | 30/30 = 100.0% |
| Mean keyword hit rate (in-scope) | 42.2% |

## Latency (ms)

| Stat | Value |
|---|---|
| Mean | 4330 |
| p50 | 4380 |
| p95 | 7272 |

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
| CPU utilization (mean/peak) | 11 / 34 % |
| CPU temperature (mean/peak) | 62 / 65 degC |

## Judge results (LLM-as-judge, model=qwen2.5:3b)

| Metric | Value |
|---|---|
| Hallucination rate (in-scope) | 25/60 = 41.7% |
| Mean completeness | 44.9% |
