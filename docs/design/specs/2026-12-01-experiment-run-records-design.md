# Run and record an experiment

A researcher can take one frozen experiment plan into their usual notebook or script workspace and return its results to the same version in Glossator. Execution takes place in the researcher's workspace. The exchange consists of a UTF-8 JSON file and two user-driven macOS file panels.

## From a protocol to a run

1. In **Evidence → Develop research ideas**, open the brief, choose **Plan experiment**, and expand a frozen version. Select **Export run file** and save the JSON alongside the notebook or script. Each export starts a separate attempt.
2. Run the study in that workspace. Keep the exported protocol and run ID intact. Fill in the `run` object with the outcome, a summary, data and code identifiers, settings, output references and measurements. Keep each attempt's raw outputs in its own folder or use versioned references so a retry can point back to its own results.
3. Use **Import run record** on the same version and select the completed JSON. **View runs** shows the returned attempts with their outcomes and output references. Importing the same record twice displays one attempt. Export a new file for a retry, including after a failure.

## File format

The schema identifier is `glossator.experiment-run.v1`. The `protocol` contains the frozen idea and all six plan fields, together with the task, brief and version identifiers, the originating brief revision, and the freeze timestamp. Import compares that snapshot with the version selected by the researcher. An edited protocol, another brief's record, or an unfinished template produces an error.

| Field in `run` | What to record |
| --- | --- |
| `id` | Keep the unique ID supplied by the export. |
| `status`, `summary` | Set the status to `completed` or `failed`. Describe what happened. A failed run may have zero measurements. |
| `data`, `code`, `settings` | Record the dataset version, notebook or script revision, and settings relevant to reproducing this attempt. |
| `outputs` | List output references such as `results/metrics.csv` or `logs/fit.log`. Glossator displays these as text. |
| `measurements` | Each entry has a `name`, a `value` (number or text), a `unit` (empty for unitless values), and an `output` matching an entry in `outputs`. Use a quoted string for exact large integers or values whose written precision matters. A completed run needs at least one measurement. |

The picker accepts one UTF-8 JSON file up to 256 KiB. Keep large results in the experiment workspace and record their filenames or other identifiers in the run.

### Example from a Python notebook

Suppose the exported file is saved as `run.json` and your analysis has already written a one-row `results/metrics.csv` with a `mean_delay_ms` column. This cell records the measured value in the handoff file.

```python
import csv
import json
from pathlib import Path

handoff = Path("run.json")
packet = json.loads(handoff.read_text(encoding="utf-8"))
output = "results/metrics.csv"
with open(output, newline="", encoding="utf-8") as stream:
    row = next(csv.DictReader(stream))

packet["run"].update(
    status="completed",
    summary="Finished the prespecified replay.",
    outputs=[output],
    measurements=[dict(name="Mean delay", value=float(row["mean_delay_ms"]),
                       unit="ms", output=output)],
)
handoff.write_text(json.dumps(packet, indent=2, allow_nan=False), encoding="utf-8")
```

If the replay failed, record `status="failed"` with the reason in `summary`. Include the available log in `outputs` and keep any valid partial measurements. Glossator records when the file was imported and preserves the submitted run. The researcher remains responsible for the measurements and their source files.
