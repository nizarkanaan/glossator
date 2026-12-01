# Experiment run handoff implementation

1. Add user-initiated export, import and history methods for a frozen plan version. Stage each export for the existing save panel. Validate the incoming format and frozen snapshot before an atomic write. Exercise repeated imports, conflicting records, cross-version mismatches, concurrent operations and older plans with local fixtures.
2. Route imports through a native single-file JSON picker with bounded reads. Pass the UTF-8 contents to the backend using the selected task, brief and version. Preserve cancellation as a normal outcome.
3. Put export, import and run history in each frozen version's disclosure. Display failed attempts, measured values, units and their output references. Keep working-plan edits across these actions and render imported text safely in narrow layouts.
4. Exercise the round trip between Glossator and a temporary notebook workspace. Record a failure and a successful retry, reopen them on their original version, and verify the original plan and research outputs. Repeat against the packaged Mac app resources.
