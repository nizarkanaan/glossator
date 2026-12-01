# Evidence-to-idea implementation plan

1. Capture one to four explicitly chosen cells from an exact revision of the current Evidence table. Verify corrected values, conflicting quotes, retractions, unavailable text and older tables with fixtures.
2. Persist the frozen evidence, model turn reference and researcher edits in task-local app data. Use the existing scheduler for generation. Test independent briefs, restart, stale edits, failed turns and reads without model calls.
3. Connect Evidence to the brief editor through enumerated native bridge methods. Let the researcher save, generate, decide and reopen from the task. Keep text accessible and drafts intact across updates.
4. Exercise the workflow with recorded source replies and fake providers. Verify a researcher decision after replacing the table, run the full Python and browser suites, and check the signed Mac build.

The later Hermes evaluation stays in the [researcher roadmap](2026-12-01-researcher-roadmap.md).
