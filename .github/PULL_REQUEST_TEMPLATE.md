## Summary

<!-- What changes and why. -->

## Type

- [ ] Bug fix
- [ ] Feature
- [ ] Knowledge-base content
- [ ] Documentation / tooling
- [ ] Affects evaluation or reported results

## Testing

- [ ] `pytest tests/unit -q` passes
- [ ] Ran on the Jetson with `./run_ascl.sh`; `/healthz` ok and `/v1/voice/healthz` ready
- [ ] Acceptance checklist (docs/OPERATIONS.md § 5) — Arabic, English, privacy, unknown-person, off-topic
- [ ] Re-ingested the knowledge base (if `data/knowledge/` changed)
- [ ] `eval/scripts/verify_paper_claims.py` still 40/40 (if verifier, agent, retriever, prompts or eval changed)

## Checklist

- [ ] Python 3.8 compatible; new dependencies pinned and installable on JetPack 5.1.2
- [ ] No secrets, `.env`, archives, model files or visitor recordings
- [ ] CHANGELOG.md updated
- [ ] Docs updated (README / docs/)
