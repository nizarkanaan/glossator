# Glossator v3 roadmap: the complete paper workstation

**December 3, 2026.** Glossator has completed both the [2026-12-01 researcher roadmap](2026-12-01-researcher-roadmap.md) and the [2026-12-02 v2 roadmap](2026-12-02-glossator-v2-roadmap.md) (including 9 scholarly sources, full-draft `.tex`/`.md` auditing, `citation_map.json` + CLI writing bridge, multi-run writing packets, Zotero/BibTeX reading-list import, and PRISMA-S search logs).

## Charter

Make Glossator feel like an **all-you-need personal research-to-paper workstation** on macOS—carrying a researcher from initial question or Zotero library all the way to a venue-formatted, deterministically audited, submission-ready LaTeX or Markdown bundle—while strictly preserving Glossator's read-only agent boundary (zero shell execution, zero TeX compilers inside `app/`, and zero file writes outside `~/Library/Application Support/Glossator` except through explicit macOS save panels).

```mermaid
flowchart TD
    A["1. Corpus & Library (9 Sources + BibTeX Import + Local PDFs + Screening)"] --> B["2. Dual-Provider Evidence Table & Idea Brief"]
    B --> C["3. Frozen Experiment Plan -> External Runs -> Multi-Run Review (R1, R2, F#, T#)"]
    C --> D["4. In-App Manuscript Studio (Venue Templates: NeurIPS / ACL / IEEE / ACM / IMRaD)"]
    D --> E["5. Inline Deterministic Audit + Rival-Provider Referee Report"]
    E -->|"Revise flagged claims or address critique"| D
    E -->|"All claims, citations & figures verified"| F["6. Export Submission Bundle ZIP (main.tex + references.bib + figures/ + tables/)"]
    F --> G["7. Post-Submission Rebuttal & Tracked Revision Mode"]
```

## Horizons

| Horizon | Milestone | What the researcher gets | Ready when |
| --- | --- | --- | --- |
| **Horizon 1 · Now** | **In-app Manuscript Studio & submission bundle export** | Open the **Manuscript** tab on any research task, bind directly to a reviewed run (plus optional multi-run ablations/controls), pick a venue template (`NeurIPS/ICML`, `ACL`, `IEEE`, `ACM`, `IMRaD LaTeX`, or `Markdown Preprint`), draft or revise sections with the Orchestrator, edit with one-click citation/measurement/figure chips, view live inline deterministic claim & figure audits, and export `<slug>-submission-bundle.zip`. | A researcher goes from a reviewed run to a complete, deterministically audited `.tex` or `.md` submission bundle ZIP (`main.tex`, `references.bib`, `figures/*`, `tables/*`, `audit-summary.json`) without leaving Glossator. |
| **Horizon 2 · Next** | **Local PDF attachment & full-text passage reading** | Attach paywalled/Zotero PDFs from the Mac directly to any Corpus paper via `NSOpenPanel` + macOS `PDFKit`. Unlocks full-paper text for dual-extractor Evidence Tables, rival-model Claim Checks, and a read-only `research_passages` MCP tool. | Paywalled papers attached by the user yield verbatim full-text quotes in Evidence Tables, Claim Checks, and Orchestrator answers. |
| **Horizon 3** | **Rival-provider peer review & rebuttal studio** | Run a pre-submission **Referee Report** via the rival provider's `reviewer` role (scoring Soundness, Novelty vs. Corpus, Protocol Fidelity, and Missing Baselines). Paste real referee comments post-submission to draft point-by-point **Rebuttals** audited against `E#` and `R#.M#`. | Every pre-submission critique cites a concrete section or Corpus paper, and every rebuttal claim passes deterministic verification. |
| **Horizon 4** | **Corpus screening (PRISMA 2020 flow) & study continuity** | Triage Corpus papers (`Include` / `Exclude` + reason), auto-populate a complete PRISMA 2020 flow table alongside the PRISMA-S log, and carry selected Corpus papers or Idea Briefs into follow-up tasks. | Large systematic reviews track full screening exclusions, and multi-question studies carry verified literature forward cleanly. |
