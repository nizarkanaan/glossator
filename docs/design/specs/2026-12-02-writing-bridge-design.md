# PaperOrchestra & headless-Codex writing bridge

Glossator keeps `app/` read-only while giving external drafting workflows (PaperOrchestra, headless Codex, or manual LaTeX/Markdown editing) verified bibliography metadata and a deterministic terminal auditor.

## `citation_map.json` in exported writing packets

When an exported writing packet includes at least one verified entry in `references.bib`, **Export writing packet** also emits `citation_map.json` at the archive root, keyed by each verified BibTeX key (`glossator1`, `glossator2`, …):

```json
{
  "glossator1": {
    "title": "Query latency under warming",
    "year": 2021,
    "paper_id": "doi:10.5/example",
    "authors": ["Ada Lovelace"],
    "venue": "Systems Workshop",
    "abstract": "Warming reduced median query latency to 11 ms.",
    "refs": ["E1"],
    "quotes": ["Latency dropped to 11 ms."],
    "sources": ["crossref"]
  }
}
```

Unverified, retracted, or unmatched papers are never written to `citation_map.json`, and private discovery queries are excluded. When no verified bibliography entry exists, `citation_map.json` is omitted alongside `references.bib`. `evidence-map.json` keeps schema `glossator.writing-packet.v1`.

## Standalone audit CLI (`scripts/writing/audit_manuscript.py`)

Run Glossator's exact `research.paragraph_audit.audit_draft` engine and `manuscript_audits` packet validator from the terminal before compiling a PDF:

```sh
python3 scripts/writing/audit_manuscript.py <writing-packet.zip|evidence-map.json> <draft.tex|draft.md> [--strict] [--needs-review-only] [--json]
```

- **Read-only & bounded:** Opens both files with `O_NOFOLLOW`, enforces the same size limits as the Mac app (24 MiB ZIP, 8 MiB `evidence-map.json`, 512 KiB / 500 sentences draft), and never modifies the packet, draft, or Glossator's app data.
- **Exit codes:** `0` on completion (and clean under `--strict`); `1` under `--strict` when any claim needs review or any `\includegraphics` figure is missing from the packet; `2` on invalid or unreadable inputs.
