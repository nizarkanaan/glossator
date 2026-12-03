---
name: glossator-experiment-runner
description: Run one approved offline experiment for a Glossator plan.
version: 1.0.0
license: MIT
platforms: [macos, linux]
metadata:
  hermes:
    category: research
    tags: [glossator, experiment, provenance, reproducible-research]
---

# Glossator Experiment Runner Skill

Run a single user-approved offline experiment from an exported Glossator `glossator.experiment-run.v1` JSON file and return a completed or failed run record with SHA-256 provenance. Does not modify Glossator's read-only literature agents, never alters frozen protocol fields, and never retries a failed run automatically.

## When to Use

- The researcher exported a planned run file (`experiment-v<N>-<id>.json`) from Glossator and asks to run an offline analysis script in their chosen workspace.
- Both valid runs and intentionally failed runs need a validated `glossator.experiment-run.v1` JSON for **Import run record**.

## Prerequisites

- Python 3.9+ available in the experiment workspace.
- A fresh Glossator planned run file (`schema: "glossator.experiment-run.v1"`, `run.status: "planned"`).
- An offline analysis script, input data file, and settings file chosen by the researcher.

## How to Run

Use `terminal` only after showing the researcher the frozen protocol and target paths and receiving explicit approval:

```sh
python3 scripts/run_experiment.py \
  --planned <planned-run.json> \
  --workspace <workspace-dir> \
  --script <analysis.py> \
  --data <inputs.csv> \
  --settings <settings.json> \
  --output <returned-run.json> \
  --runner-label "hermes-agent"
```

## Quick Reference

| Flag | Purpose |
| --- | --- |
| `--planned` | Fresh `glossator.experiment-run.v1` file (`status: "planned"`). |
| `--workspace` | Researcher-selected experiment directory (`runs/<run.id>/` is created here). |
| `--script` | Offline analysis script accepting `--run-dir`, `--data`, `--settings`, `--protocol`. |
| `--data` | Input dataset file (hashed with SHA-256; missing files produce a failed run). |
| `--settings` | Experiment settings file (hashed with SHA-256). |
| `--output` | Destination path for the returned completed or failed run JSON. |
| `--timeout` | Execution timeout in seconds (default `120`). |

## Procedure

1. Inspect `<planned-run.json>` with `read_file` and confirm `schema == "glossator.experiment-run.v1"` and `run.status == "planned"`.
2. Present `protocol.idea`, `protocol.fields.stopping_rule`, and the exact workspace, script, data, and settings paths to the researcher. Wait for explicit approval before invoking `terminal`.
3. Execute `scripts/run_experiment.py` via `terminal`. Do not bypass command approval.
4. Inspect the printed `STATUS=` line and `<returned-run.json>` with `read_file`.
5. Report the status (`completed` or `failed`), the measurements or `runs/<run.id>/failure.log` diagnostic, and the path to `<returned-run.json>` so the researcher can import it into Glossator.

## Pitfalls

- **Reusing a run ID:** `scripts/run_experiment.py` refuses to overwrite an existing `runs/<run.id>/` directory. Export a fresh planned run file from Glossator for every retry.
- **Editing frozen fields:** Never modify `schema`, `protocol`, `run.id`, or `instructions`—Glossator rejects mismatched protocols on import.
- **Silent retries or fabricated metrics:** On failure, return the `status: "failed"` record with `measurements: []` and `failure.log` intact.

## Verification

Confirm `<returned-run.json>` contains `schema: "glossator.experiment-run.v1"`, unchanged `protocol` and `run.id`, SHA-256 digests in `run.data`, `run.code` (including `skill glossator-experiment-runner@1.0.0`), and `run.settings`, and either measurements linked to existing files in `run.outputs` (`completed`) or `runs/<run.id>/failure.log` with `measurements: []` (`failed`).
