# Optional Hermes Agent experiment runner

Glossator’s literature agents remain strictly read-only. Running an experiment happens outside Glossator in a researcher-selected workspace using the existing `glossator.experiment-run.v1` file handoff.

## Integration shape

The optional Hermes runner lives outside `app/` as a portable Hermes Agent skill (`scripts/hermes/glossator-experiment-runner/`):
- `SKILL.md` — Hermes-standard skill instructions (`description` ≤ 60 chars, `read_file`/`terminal` tool references, separate researcher approval required before executing any command, forbidding edits to frozen protocol fields and silent retries).
- `scripts/run_experiment.py` — bounded, zero-dependency execution wrapper that runs one user-approved offline Python analysis script, hashes `data`, `code`, `settings`, and `SKILL.md` (with skill version), and writes a validated `glossator.experiment-run.v1` JSON (`completed` or `failed`) for import back into Glossator.

## Benchmark criteria (Hermes vs. notebook)

Before considering any deeper integration in Glossator’s UI, evaluate the skill on one short offline analysis (the slicing study) with both a valid input and an intentionally failed input:
1. **Fewer hands-on steps** than executing the notebook and hand-editing the JSON run file.
2. **Exact metric reproduction** (`20 of 20` on `summary.csv#id=joint`) with verifiable SHA-256 provenance for protocol, data, code, settings, and skill version.
3. **Diagnosable failure** on a missing or corrupted input: `status: "failed"`, `measurements: []`, diagnostic `runs/<run.id>/failure.log`, and clean import into Glossator without fabricating numbers or retrying automatically.
