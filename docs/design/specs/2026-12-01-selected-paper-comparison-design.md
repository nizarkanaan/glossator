# Compare selected papers in Corpus

A researcher can compare a shortlist of papers on the same questions, then take the results and their source information into a spreadsheet.

## Selecting papers

Each retrieved paper in Corpus has a checkbox. Selections belong to the current task and retain their order across filtering, sorting and changing tabs. The count includes selected papers outside the current filter. A researcher can choose 1–50 papers, including unchecked or retracted records. References in the separate unverified list have no confirmed match to select.

**Compare selected papers** opens the existing Evidence column picker. The researcher can review the selected titles, choose preset or custom columns, and cancel back to Corpus. When a table already exists, the picker explains that its decisions will be replaced and requires **Replace table and fill**. Starting extraction uses the task’s existing scope and team approval flow.

## Identity and export

The backend accepts an ordered list of task-local Corpus entry identifiers. Existing corpora receive stable identifiers on read, and normal corpus writes retain them across metadata updates. An invalid selection leaves the saved table intact.

Each CSV row retains the paper identifier when available, the known retraction status, and the kind of text available to the extractors. A retraction reported by either the source or the citation checker is enough to mark a row retracted. A verified citation alone leaves the retraction status unknown. Source type describes the material for the row as a whole. Individual extracted values retain their quotes in Evidence.
