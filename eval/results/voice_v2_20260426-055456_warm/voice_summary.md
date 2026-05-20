# Voice Pipeline Latency Breakdown

Date: 2026-04-26 05:54 UTC
Queries evaluated: 20
Queries with successful reply: 20

## Per-stage latency (ms)

| Stage | n | p50 | p95 | mean |
|---|---|---|---|---|
| stt | 1 | 0 | 0 | 0 |
| agent_total | 20 | 11 | 76 | 24 |
| tts | 20 | 0 | 0 | 0 |

## End-to-end (voice in → voice out)

| Metric | Value (ms) |
|---|---|
| p50 | 11 |
| p95 | 76 |
| mean | 25 |

## Per-language end-to-end latency (ms)

| Language | n | p50 | p95 | mean |
|---|---|---|---|---|
| en | 10 | 11 | 87 | 26 |
| ar | 10 | 10 | 69 | 23 |

## Per-category end-to-end latency (ms)

| Category | n | p50 |
|---|---|---|
| in_scope | 14 | 11 |
| out_of_scope | 6 | 69 |