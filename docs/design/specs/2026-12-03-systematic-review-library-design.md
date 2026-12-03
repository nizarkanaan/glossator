# Systematic-review PRISMA-S logs and Zotero / BibTeX reading-list import

In a research task's **Corpus** tab, two library controls support systematic reviews and existing reference collections while keeping Glossator read-only:

## 1. Zotero / BibTeX reading-list import (`corpus_import_bibtex`)

- Choose **Import BibTeX (.bib)** in the Corpus tab (available even before any agent searches run).
- The native macOS picker (`NSOpenPanel`, `O_NOFOLLOW | O_NONBLOCK`, 2 MiB UTF-8 limit) reads the selected `.bib` file and sends only `{task_id, name, bibtex_text}` to the backend—never local file paths.
- [`app/backend/research/bibtex_import.py`](../../../app/backend/research/bibtex_import.py) parses Zotero / Better BibTeX / standard BibTeX entries (handling `@string` macros, nested braces, LaTeX diacritics, `Last, First` and corporate authors, DOIs, arXiv `eprint`/DOI/URL identifiers, and `https://`-only URLs) into normalized paper records (`sources: ['bibtex_import']`).
- Imported records merge into the task's `corpus.json` using Glossator's standard deduplication (`records.same_paper`), remain unverified (`check: null`) until checked by the citation checker, and can be selected immediately for **Compare selected papers** or citation verification.

## 2. PRISMA-S search log export (`prisma_log_export`)

- Choose **Export PRISMA-S log** in the Corpus tab to save `<task-slug>-prisma-s-log.zip` through the macOS save panel.
- The ZIP contains both `prisma-s-log.md` (a publication-ready Markdown supplement) and `prisma-s-log.json` (`schema: glossator.prisma-s-log.v1`), assembled by [`app/backend/research/prisma_log.py`](../../../app/backend/research/prisma_log.py) from the root task and subagent timelines, optional per-call limits in `search-log.jsonl` (without changing the frozen `events.md` contract), and the task's Corpus:
  - **PRISMA-S items 1 & 9:** Databases queried and task scope policies (`allow` / `ask` / `off`).
  - **PRISMA-S items 8, 9 & 13:** Full search strategies (exact queries, UTC timestamps, agent role, databases searched, skipped sources, year/limit restrictions, and returned counts).
  - **PRISMA-S item 4:** Citation-chasing calls (`research_citations`) and imported BibTeX reading lists.
  - **PRISMA-S items 15 & 16:** Pre-deduplication record counts, unique post-deduplication Corpus count, estimated duplicates removed, citation-check verdicts, and explicit truncation/cap caveats.
