# Corpus Screening (PRISMA 2020 Flow) & Study Continuity

**Status:** Implemented (v3 Horizon 4).  
**Roadmap:** `docs/design/plans/2026-12-03-glossator-v3-paper-workstation-roadmap.md`.

## Problem

Systematic reviews require recording explicit Include/Exclude decisions and exclusion reasons for every screened paper so the final PRISMA 2020 flow diagram is accurate. In addition, multi-stage studies often need to carry a curated subset of verified papers (and their attached paywalled PDFs) into a new follow-up research question without re-searching or re-attaching files.

## Design

### 1. Per-paper Corpus screening (`corpus_screen`)

- Each Corpus paper supports an optional `screening` object: `{decision: "include" | "exclude", reason: str, at: iso_utc}` (omitted when `"unscreened"`).
- `corpus_screen({task_id, selection_id, decision, reason?})` updates `corpus.json`, emits a `corpus` event, and appends an audit entry (`kind: "corpus_screen"`).
- **PRISMA 2020 flow in `prisma_log.py`:** `build_log(...)` automatically computes `screening` (`records_screened`, `unscreened`, `included`, `excluded`, `fulltext_attached`, and grouped `exclusion_reasons`). `to_markdown(...)` appends **Section 5. PRISMA 2020 screening and inclusion flow** and an **Exclusion reasons** table to `prisma-s-log.md`.

### 2. Study continuity (`corpus_carry_forward`)

- `corpus_carry_forward({task_id, paper_ids, title})` validates that all `1..50` `paper_ids` exist in the source task's Corpus before creating a new root research task via `agent_create` (requiring fresh scope approval as with any new task).
- Copies each selected paper into the new task's `corpus.json` with `carry_forward` provenance naming the source study, preserves `check` verdicts (`verified` / `retracted`), and copies any attached local PDF text files (`fulltext/<cache_key>.txt` + `local_pdf` metadata) into the new task's `fulltext/` directory.

### 3. Corpus UI & Native Allowlist

- Added **Included** and **Excluded** filter buttons to the Corpus tab (`app/ui/corpus.js`).
- Added compact **Include** / **Exclude** toggle buttons (plus an inline exclusion-reason input when excluded) on every Corpus paper.
- Added **Carry selected to new study** next to **Compare selected papers** with a compact inline title form.
- Added `"corpus_screen"` and `"corpus_carry_forward"` to `allowedMethods` in `app/macos/main.swift`.
