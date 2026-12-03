# In-app Manuscript Studio and submission bundle export

Open the **Manuscript** tab on any root research task to draft, edit, deterministically audit, and export a venue-structured paper directly from your reviewed evidence and runs—without round-tripping writing packet ZIPs outside the app.

## Workflow & boundaries

1. **Bind to reviewed evidence:** Select a saved Idea Brief, Frozen Experiment Plan version, reviewed primary run (`R1`), optional additional runs (`R2…`), and a venue template (`NeurIPS / ICML`, `ACL`, `IEEE`, `ACM`, `IMRaD LaTeX`, or `Markdown Preprint`). Rebinding updates the bound evidence map (`glossator.writing-packet.v1`) and template format while preserving matching section prose.
2. **Edit & insert verified references:** Edit paper title, authors, and ordered sections (`Abstract`, `Introduction`, …). Quick-insert chips insert verified `\cite{glossatorN}` keys (or Markdown DOI/arXiv links), `M#` / `R#.M#` measurement tags, and `\includegraphics{figures/...}` blocks directly at the cursor.
3. **Protected assistant section drafting:** Choose **Draft section with assistant** (or **Revise flagged claims**) on any section. Just like Experiment Plan drafting, the turn runs read-only under the task's approved scope and token budget, evaluates the proposed prose with `paragraph_audit`, and stages the result for review (**Adopt section** or **Discard**) without overwriting your saved manuscript.
4. **Live deterministic audit & submission bundle:** Every save runs `paragraph_audit.audit_draft` over the assembled `main.tex` or `manuscript.md`, reporting traced vs. needs-review claims and matched vs. missing figures per section. **Export submission bundle (.zip)** writes `main.tex` (or `manuscript.md`), `references.bib`, `citation_map.json`, `figures/*` (`figures/info.json`), `tables/*`, `audit-summary.json`, and `README-compile.md` through the macOS save panel—never running TeX compilers inside Glossator.
