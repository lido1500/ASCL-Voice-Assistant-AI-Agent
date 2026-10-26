---
name: Bug report
about: Something on the robot or kiosk does not work as documented
labels: bug
---

## What happened

<!-- Expected vs actual. -->

## Steps to reproduce

1.
2.

## Environment

- Mode: kiosk (`ENABLE_VOICE_LOOP=false`) / robot voice (`true`)
- Language of the question: Arabic / English
- Version or commit:
- Power mode (`sudo nvpmodel -q`):

## Diagnostics

```text
# ./run_ascl.sh health
# curl -s http://127.0.0.1:8080/v1/voice/healthz
# relevant log lines (remove any token values)
```
