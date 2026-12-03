# Rival-Provider Peer Review & Rebuttal Studio

**Status:** Implemented (v3 Horizon 3).  
**Roadmap:** `docs/design/plans/2026-12-03-glossator-v3-paper-workstation-roadmap.md`.

## Problem

Before submitting a paper, authors benefit from an adversarial, independent peer review grounded in their actual protocol, experiments, and retrieved Corpus. After submission, authors need to track referee comments, draft point-by-point responses without introducing unsupported numbers or citations, and export a clean rebuttal letter.

## Design

### 1. Rival-provider Referee Report (`manuscript_referee_start`)

- **Rival provider selection (`manuscript_review.pick_rival_provider`):** Uses `routing.roles.reviewer` when configured to a provider different from the task's Orchestrator; otherwise automatically selects the opposite provider (`codex` if task is `claude`, `claude` if task is `codex`).
- **Execution boundary:** Runs as an isolated, read-only `IdeaTurn` with optional `provider`/`model`/`effort` overrides (`runtime.make_factory(app).for_provider(...)`), never passing the Orchestrator's model ID to the rival provider and never granting shell or filesystem access.
- **Structured output (`tasks/<task_id>/manuscript/referee.json`):**
  - `overall_recommendation`: `accept` | `weak_accept` | `borderline` | `weak_reject` | `reject`
  - `summary`: 2–4 sentence overview
  - `scores`: 1–5 integer score + rationale for `soundness`, `novelty_vs_corpus`, `protocol_fidelity`, and `baselines_and_ablation`
  - `critiques`: up to 12 items (`id`, `severity`, `target_section`, `reference`, `comment`, `suggestion`)
- **Actionable links in UI:** Each critique offers **Go to `<section>`** (jumps back to the Draft editor and focuses that section) and **Copy to Rebuttal** (creates a rebuttal item directly in the Rebuttal Studio).

### 2. Audited Rebuttal Studio (`manuscript_rebuttal_*`)

- **Persistence (`tasks/<task_id>/manuscript/rebuttals.json`):** Holds up to 40 referee comments (`id`, `reviewer`, `comment`, `response`, `status`: `open` | `drafted` | `resolved`, `audit`, `updated_at`).
- **Deterministic claim audit:** Every saved rebuttal response runs through `paragraph_audit.audit_draft(ledger, response, kind='markdown')` against the bound evidence packet (`E#`, `M#`, `R#.M#`, `F#`, retractions). Flagged claims are highlighted inline.
- **Assistant rebuttal drafting (`manuscript_rebuttal_draft`):** Runs a protected read-only turn grounded in the evidence packet and manuscript sections, returning `{"response": "..."}` with an automatic deterministic `audit_summary` shown before adoption.
- **Rebuttal export (`manuscript_rebuttal_export`):** Exports a clean, reviewer-grouped `rebuttal-<slug>.md` with a deterministic verification summary footer through the macOS save panel.

### 3. UI & Allowlist

- Added a 3-button sub-nav (`Draft` | `Referee Report` | `Rebuttal`) inside the **Manuscript** tab (`app/ui/manuscript.js`, `app/ui/desk.css`), keeping `Draft` active by default and fitting light/dark layouts down to 320px.
- Added the 5 new RPC methods to `allowedMethods` in `app/macos/main.swift`.
