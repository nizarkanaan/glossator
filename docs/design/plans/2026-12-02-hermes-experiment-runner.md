# Optional Hermes Agent experiment runner implementation

1. Package a portable Hermes skill (`scripts/hermes/glossator-experiment-runner/SKILL.md` and `run_experiment.py`) using the frozen `glossator.experiment-run.v1` exchange contract with SHA-256 provenance for data, code, settings, and skill version.
2. Cover completed runs, missing-input failures, script-error failures, invalid result outputs, and no-silent-retry immutability in `tests/test_hermes_runner.py` round-tripping through Glossator’s `experiment_run_export` and `experiment_run_import`.
3. Run an offline benchmark on the slicing study data (completed 20-of-20 run + intentionally corrupted input) in `workspace-data/hermes-runner-trial/`, and record what remains for a live Hermes CLI run once `hermes` is installed.
