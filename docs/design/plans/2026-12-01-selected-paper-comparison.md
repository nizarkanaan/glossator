# Compare selected papers in Corpus

1. Extend the existing CSV after its value and decision columns. Preserve metadata for new tables and match older rows conservatively against their task corpus.
2. Give each Corpus entry a task-local identifier, including older entries and papers without external identifiers. Resolve the whole ordered selection before replacing the table.
3. Add checkboxes and a selection count to Corpus. Reuse the Evidence column picker, with an explicit replacement action for an existing table and a way back to Corpus.
4. Test ambiguous identifiers, retraction signals, row source types, and the selection limit with fixtures. Exercise cancellation, filtering, scope and team approvals, and CSV export through the browser with the real backend and a simulated native save panel.
