---
name: glossator-experiment-runner
version: 1.0.0
description: Run one user-approved offline experiment from a Glossator frozen protocol file and return a validated glossator.experiment-run.v1 completed or failed run record.
---

# Glossator Experiment Runner (Optional Hermes Skill)

Use this skill only when the researcher explicitly asks to run an offline experiment exported from Glossator (`glossator.experiment-run.v1`) in their chosen experiment workspace.

## Boundaries

1. **Separate approval required.** Before executing any command, show the researcher the frozen protocol summary (`protocol.idea`, `protocol.fields.stopping_rule`), the exact workspace path, script, data file, and settings file, and wait for explicit approval in Hermes (`once` or `session`, never bypass approvals).
2. **Never edit frozen fields.** Keep `schema`, `protocol`, `run.id`, and `instructions` byte-for-byte unchanged.
3. **Never retry silently or fabricate results.** Each attempt gets one immutable directory `runs/<run.id>/`. If the script fails or an input is missing, return the `status: "failed"` record with `runs/<run.id>/failure.log` and `measurements: []`. A retry requires a fresh planned run file exported from Glossator.
4. **Record full provenance.** Every returned run record must include SHA-256 digests for `data`, `code`, `settings`, and this skill (`glossator-experiment-runner@1.0.0`).

## Workflow

1. Inspect the exported `experiment-v<N>-<id>.json` file and confirm `schema == "glossator.experiment-run.v1"` and `run.status == "planned"`.
2. Confirm with the researcher which workspace, analysis script, input data file, and settings file to run.
3. Execute the bundled runner wrapper (never bypass Hermes command approval):
   ```sh
   python3 <skill_dir>/run_experiment.py \
     --planned <planned-run.json> \
     --workspace <workspace-dir> \
     --script <analysis.py> \
     --data <inputs.csv> \
     --settings <settings.json> \
     --output <returned-run.json> \
     --runner-label "hermes-agent"
   ```
4. Report the resulting status (`completed` or `failed`), the recorded measurements or `failure.log` diagnostic, and the path to `<returned-run.json>` so the researcher can import it into Glossator via **Import run record**.
