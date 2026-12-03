# Glossator v2 roadmap: from verified evidence to auditable manuscripts

**December 2, 2026.** Glossator has completed all six core milestones of the [2026-12-01 researcher roadmap](2026-12-01-researcher-roadmap.md), expanded to nine scholarly sources (Semantic Scholar, OpenAlex, arXiv, Crossref, Unpaywall, DBLP, PubMed, Europe PMC and IEEE Xplore), added user-selected figures and tables with `figures/info.json` to writing packets, and validated both the PaperOrchestra/headless-Codex writing handoff and the optional Hermes Agent experiment runner skill.

## Charter

Optimize Glossator as a **personal research workstation** on macOS, tightening the loop between verified evidence packets, full LaTeX/Markdown manuscripts (authored by hand, headless Codex, or PaperOrchestra), and deterministic claim/citation/figure auditing. **Gemini** as a third provider and **shareable/notarized macOS distribution** are explicitly deferred for now.

```mermaid
flowchart TD
    A["Glossator: 9 Sources · Evidence Table · Idea Brief"] --> B["Frozen Experiment Plan"]
    B --> C["External Run (Notebook / Script / Hermes Skill)"]
    C --> D["Result Comparison + Attached Figures & Tables (F#/T#)"]
    D --> E["Writing Packet ZIP (Multi-Run Ready)<br/>idea_sparse.md · experimental_log.md · evidence-map.json<br/>references.bib · citation_map.json · figures/info.json"]
    E --> F["Drafting (Author / Headless Codex / PaperOrchestra)"]
    F --> G["Full-Draft Auditor (In-App .tex/.md Picker + CLI)<br/>Checks Claims, Citations, Figures, Tables & Exclusions"]
    G -->|Flagged claims or unverified citations| F
    G -->|All claims traced| H["Submission-Ready LaTeX / PDF"]
```

## Horizons

| Horizon | Milestone | What the researcher gets | Ready when |
| --- | --- | --- | --- |
| **Horizon 1 · Now** | **Full-draft & LaTeX manuscript audit** | Select a `.tex` or `.md` draft via macOS `NSOpenPanel` (up to 512 KiB / 500 sentences) alongside pasted paragraphs. LaTeX-aware parsing strips comments/macros, checks `\cite{...}` against `references.bib`, verifies `\includegraphics{figures/...}` and `\caption{...}` against `exhibits`, and groups findings by section with a **Needs review** filter. | A full multi-section `.tex` or `.md` draft produced by headless Codex or PaperOrchestra audits in one pass, surfacing every untraced number, unverified citation, and figure caption mismatch. |
| **Horizon 2 · Next** | **PaperOrchestra & headless-Codex writing bridge** | Emit PaperOrchestra-compatible `citation_map.json` alongside `references.bib` and `figures/info.json` inside writing packets. Ship a standalone CLI (`scripts/writing/audit_manuscript.py <packet.zip> <draft.tex|md>`) running Glossator’s exact `paragraph_audit` engine so drafting pipelines can self-check drafts before PDF compilation. | A headless Codex or PaperOrchestra run consumes `raw_materials/` (reusing Glossator’s verified bibliography and figures) and automatically runs `audit_manuscript.py` to catch unsupported claims before review. |
| **Horizon 3** | **Multi-run writing packets** | Keep single-run export as the one-click default, with an optional picker to include additional runs (main run + ablations + failed/negative controls) under namespaced IDs (`R1.M1`, `R2.M1`, `R1.F1`) and a side-by-side summary table in `experimental_log.md`. | A multi-run study exports into one backwards-compatible writing packet ZIP and manuscript sentences trace to the exact run and output row. |
| **Horizon 4 · Deferred** | **On-demand expansions** | Local browser UI verification & Mac app rebuilds; systematic-review PRISMA-S logs & Zotero/BibTeX reading-list import; Gemini as a 3rd provider; self-contained/notarized macOS build for labmates. | Pulled forward only when an active study or collaborator requires it. |

## Design decisions (approved 2026-12-02)

1. **Full-draft audit input:** Add a native `.tex`/`.md` file picker (`NSOpenPanel`, `O_NOFOLLOW | O_NONBLOCK`, bounded reads) to the Report tab while keeping the pasted-paragraph box.
2. **Writing bridge surface:** Emit `citation_map.json` in the writing packet ZIP and keep the terminal audit/handoff runner under `scripts/writing/` so Glossator’s `app/` stays strictly read-only.
3. **Scope focus:** Personal macOS workstation first; defer Gemini and notarized distribution.
