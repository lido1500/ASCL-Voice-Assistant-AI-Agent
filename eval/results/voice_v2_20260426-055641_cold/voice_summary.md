# Voice Pipeline Latency Breakdown

Date: 2026-04-26 05:58 UTC
Queries evaluated: 20
Queries with successful reply: 20

## Per-stage latency (ms)

| Stage | n | p50 | p95 | mean |
|---|---|---|---|---|
| agent_total | 20 | 6915 | 10228 | 5825 |
| tts | 20 | 0 | 0 | 0 |

## End-to-end (voice in → voice out)

| Metric | Value (ms) |
|---|---|
| p50 | 6915 |
| p95 | 10228 |
| mean | 5825 |

## Per-language end-to-end latency (ms)

| Language | n | p50 | p95 | mean |
|---|---|---|---|---|
| en | 10 | 6046 | 8372 | 5015 |
| ar | 10 | 8271 | 10263 | 6634 |

## Per-category end-to-end latency (ms)

| Category | n | p50 |
|---|---|---|
| in_scope | 14 | 7892 |
| out_of_scope | 6 | 97 |