# Multi-run writing packets

Single-run export remains the one-click default in **Compare prediction with results**. When a frozen protocol version has additional imported runs (ablations, retries, or failed/negative controls), **Include additional runs (optional)** lets the researcher select up to 8 sibling runs from the same protocol version to bundle into one writing packet ZIP (`extra_run_ids`).

## Inside a multi-run writing packet

- **Backwards-compatible `evidence-map.json` (`glossator.writing-packet.v1`):** Keeps top-level `run`, `review`, and `exhibits` for the primary run so single-run consumers continue to work, and adds a `runs` array (`R1`, `R2`, …) with per-run namespaced measurements (`R1.M1`, `R2.M1`), exhibits (`R1.F1`, `R2.F1`, `R1.T1`), and optional saved reviews (`review: null` for unreviewed runs such as failed controls).
- **Side-by-side summary table in `experimental_log.md`:** Summarizes each run (`R1`, `R2`, …), its run ID, status, key measurements, saved review status, and reported outcome before listing each run's full details under `## Run R1 (Primary)`, `## Run R2`, …
- **Collision-safe exhibits & `figures/info.json`:** Attached figures and tables across all selected runs share collision-safe paths under `figures/` and `tables/`, and `figures/info.json` records `run_ref`, `ref`, `measurements`, and `outputs` for each figure.
- **Per-run manuscript auditing:** [`paragraph_audit.py`](../../../app/backend/research/paragraph_audit.py) and [`scripts/writing/audit_manuscript.py`](../../../scripts/writing/audit_manuscript.py) evaluate each run with its own status and exclusions, flag untagged values that match multiple runs as ambiguous, trace `[R1.M1]` / `[R2.M1]` / `[R2.F1]` to the exact run and output row, and match `\includegraphics{...}` against figures from any included run.
