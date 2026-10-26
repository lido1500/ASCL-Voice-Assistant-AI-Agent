# Contributing

Guidelines for ASCL members and authorised collaborators working on this private repository.

## Branches and releases

| Branch / tag | Purpose |
|---|---|
| `main` | What runs on the lab Jetson. Protected: changes arrive by pull request |
| `feature/<topic>`, `fix/<topic>` | Work branches |
| `release/vX.Y.Z` | Release preparation |
| `paper-v1.0.0` | Frozen code behind the paper's numbers — never commit to this branch |

Versions follow [Semantic Versioning](https://semver.org/); record every change in [CHANGELOG.md](CHANGELOG.md).

## Platform constraints

- Target runtime is **Python 3.8** on JetPack 5.1.2 (aarch64). Do not use syntax or packages that need 3.9+ (e.g. `list[str]` at runtime, `match`, `posthog>=4`).
- PyTorch must stay the NVIDIA L4T wheel; do not add `torch` to `requirements.txt`.
- Pin every new dependency and check it installs on the Jetson before merging.

## Workflow

1. Branch from `main`.
2. Make focused commits with clear messages (`fix(api): …`, `feat(kiosk): …`, `docs: …`).
3. Run the checks locally:

   ```bash
   source activate_agent.sh
   pytest tests/unit -q
   python -m compileall -q src scripts eval/scripts
   ```

4. If you changed retrieval, prompts, the verifier or the knowledge base, test on the Jetson: `./run_ascl.sh`, then the acceptance checklist in [docs/OPERATIONS.md](docs/OPERATIONS.md#5-verifying-a-running-system). Re-ingest after knowledge-base edits.
5. Open a pull request using the template. CI must pass.

## Changes that affect reported results

The verifier (`src/ascl/llm/verifier.py`), agent pipeline, retriever, prompts, evaluation data and `eval/` scripts determine the paper's numbers. Changes there must:

- keep `python3 eval/scripts/verify_paper_claims.py` at 40/40 against the archived results, and
- be called out in the pull request, with new evaluation results if behaviour changes.

## Knowledge base

`data/knowledge/en/*.md` and `data/knowledge/ar/*.md` are parallel. Edit both languages together, keep only visitor-approved information, and re-ingest (`python -m ascl.rag.ingest --clear`; expect the chunk count to change only if content length changed).

## Never commit

`.env`, tokens, `data/chroma/`, `.venv/`, model files, audio recordings of visitors, backup archives (`*.tar.gz`, `*.7z`), or material from unrelated projects. CI runs a secret scan on every push.
