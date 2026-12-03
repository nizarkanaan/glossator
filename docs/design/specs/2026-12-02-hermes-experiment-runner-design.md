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

## Live trial findings (December 2, 2026)

Ran Hermes Agent (`NousResearch/hermes-agent`, `--provider anthropic -m claude-sonnet-5-5 -s glossator-experiment-runner`) in an isolated workspace against two fresh planned runs exported from Glossator:
- **Valid slicing input (`per-trace.csv`):** Reproduced all four `20 of 20` metrics (`resource`, `delay`, `service`, `joint`), recorded SHA-256 digests for `slicing_eval.py`, `per-trace.csv`, `settings.json`, and `skill glossator-experiment-runner@1.0.0`, and imported cleanly into Glossator (`2985bc85203b4ded8626ac2ca9c22902`). On a re-run against the same run ID, Hermes honored the runner's refusal without deleting `runs/<id>/` or editing `run.id`.
- **Intentionally failed input (`per-trace-truncated.csv`, 19 of 20 pairs):** Returned `status: "failed"`, `measurements: []`, and `runs/3d760dbb0d6e4856bb51594fd1b7ec2f/failure.log` (`Incomplete paired traces: found 19 of 20 expected trace pairs.`), without retrying or fabricating metrics, and imported cleanly into Glossator (`3d760dbb0d6e4856bb51594fd1b7ec2f`).
- **Safety gate observation:** Hermes's own approval boundary blocked inline `python3 -c` inspection in single-query mode, prompting the agent to fall back to `read_file` and execute only the explicit `scripts/run_experiment.py` invocation.
- **Verdict:** The standalone skill + wrapper meets all three roadmap criteria with zero changes to Glossator's read-only `app/` codebase; no deeper UI coupling is needed unless recurring multi-run workflows justify it.
