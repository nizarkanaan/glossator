# Local PDF attachment & full-text passage reading

**Status:** Implemented (v3 Horizon 2).  
**Roadmap:** `docs/design/plans/2026-12-03-glossator-v3-paper-workstation-roadmap.md`.

## Problem

Many scholarly papers are paywalled (ACM, IEEE, Springer, Nature, Elsevier) and have no open-access PDF URL. Previously, Glossator could only read full text for papers with an `arxiv_id` or `oa_url`, leaving Claim Check, dual-provider Evidence Tables, and research subagents restricted to abstracts for paywalled studies even when the researcher already has the licensed PDF on disk (or in Zotero).

## Design

### 1. Native PDF picker & text extraction boundary (`app/macos/main.swift`)

- The Corpus tab calls `corpus_pdf_attach({task_id, selection_id})`.
- The Swift WebKit bridge intercepts `corpus_pdf_attach` before generic JSON-RPC forwarding, validates `task_id` and `selection_id` (64-char hex), and rejects any page-supplied `path`, `filename`, or `pdf_text`.
- macOS `NSOpenPanel` opens for `.pdf` files only. The file is opened with `O_NOFOLLOW | O_NONBLOCK`, verified to be a regular file `<= 16 MiB` with a `%PDF-` header.
- Text is extracted in Swift using Apple's `PDFKit` (`PDFDocument(data:)?.string`), capped at `2_000_000` characters. Scanned PDFs with no embedded text layer return a clear error rather than attaching blank text.
- Only `{task_id, selection_id, name, pdf_text}` is sent to the Python backend. Neither the file path nor raw PDF bytes ever cross the bridge.

### 2. Per-task storage & corpus state (`app/backend/scheduler.py`, `app/backend/library_api.py`)

- `corpus_pdf_attach` resolves the paper in the task's Corpus by `selection_id`, cleans the extracted text (`research.fulltext.clean`), writes it to `tasks/<task_id>/fulltext/<cache_key(paper)>.txt` (bounded by `fulltext.MAX_TEXT`), and records `{filename, chars, attached_at}` as `local_pdf` on the Corpus entry.
- `corpus_pdf_remove` removes `local_pdf` from the Corpus entry and deletes `tasks/<task_id>/fulltext/<cache_key(paper)>.txt`.
- Both operations emit a `corpus` event and append an audit entry without storing file paths or paper text in the audit log.

### 3. Automatic full-text unlock for Claim Check, Evidence Tables, and agents

- `claims_pending` and `table_pending` check `tasks/<task_id>/fulltext/<cache_key(paper)>.txt` before inspecting `arxiv_id` or `oa_url`. Paywalled papers with an attached local PDF immediately supply full-text passages without any network call.
- A read-only MCP tool `research_passages({id, query, limit?})` is offered to research tasks alongside `research_corpus`:
  - Resolves `id` against the task's Corpus (`selection_id`, `doi`, `arxiv_id`, or `paper_id`).
  - Reads `tasks/<task_id>/fulltext/<cache_key(paper)>.txt` when present (`source: "local_pdf"` or `"fulltext"`), falling back to the paper's abstract (`source: "abstract"`) if no full text is cached.
  - Selects the top matching passages for `query` using `research.fulltext.passages(...)` (bounded to 1..8 passages) and returns them wrapped as untrusted content through the MCP bridge.
  - Makes zero network calls and never grants agents direct filesystem access.

### 4. Corpus UI (`app/ui/corpus.js`, `app/ui/agent.js`, `app/ui/desk.css`)

- Each Corpus paper renders a `.corpus-pdf-row` with an **Attach PDF** button, or **PDF attached: `<filename>`** with a **Remove PDF** button.
- Controls are accessible, responsive down to 320px, and styled solely with variables from `app/ui/desk.css`.
