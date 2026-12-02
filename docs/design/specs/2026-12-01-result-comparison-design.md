# Compare prediction with results

Open **View runs** on a frozen protocol version. Select **Compare prediction with results** on the attempt you want to interpret. The comparison puts the original prediction and stopping rule beside the imported outcome. Each observation carries its reported name, value, unit and output reference. Failed attempts can have partial measurements or a failure summary alone.

The researcher first assesses how the observations bear on the prediction, then chooses to advance, narrow, repeat or stop. A reason is required. Two optional notes capture uncertainty and deviations from the plan. A technically successful run can still have inconclusive scientific results. Only the researcher assigns the assessment and decision.

Each save adds a dated review to that run's history. Earlier reviews remain readable if the researcher changes their interpretation. A retry has its own review history, as does a run against another frozen version. The comparison reads the original plan and imported run from app data. Output references are displayed exactly as reported, so the researcher can locate them in the external workspace.

## Storage and scope

The native UI calls `experiment_result_get` and `experiment_result_save` with a research task, brief, frozen version and imported run ID. Save also supplies the last observed review revision. The backend resolves the target before reading or appending its history. It serializes saves under the application lock and atomically writes a versioned file in the run directory's `reviews` subfolder. A stale save returns an error so the researcher can review the newer entry. Opening an existing run with no review requires no migration.

The review belongs to this attempt. The idea brief retains its own research decision, and each new review is an explicit local action. No model, network connection or experiment execution is needed.
