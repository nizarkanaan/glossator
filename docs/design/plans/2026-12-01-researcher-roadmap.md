# Glossator roadmap from literature to a paper

**Status (2026-12-02): Completed.** All six milestones, figures/tables in writing packets, the PaperOrchestra/headless-Codex handoff validation, and the optional Hermes Agent runner trial are complete. See the active [Glossator v2 roadmap](2026-12-02-glossator-v2-roadmap.md) for the next horizons.

**December 1, 2026.** A researcher can compare papers, develop ideas from the evidence and save the idea they choose. A frozen experiment plan can now be exported to a notebook or script workspace. Completed and failed attempts link back to that version. Researchers can compare observed results with the frozen prediction and record their decisions. A reviewed attempt can be exported as a writing packet. The current build uses that packet to audit a manuscript paragraph.

## Charter

Plan for one researcher moving from a literature search to a review, open questions, candidate ideas, experiments and a manuscript. Rank work by the decision it unlocks and the evidence the researcher can carry forward. The horizons express proposed release order. Develop research ideas is the first build. Hermes Agent is a candidate for a later, optional experiment runner.

## Canonical sources

- Glossator’s merged baseline is `095acc7`, which includes idea briefs, experiment plans, imported runs, result comparisons and writing packets. The app guide and design records describe discovery, comparison, export and the idea-challenge preset. [Research workspace](../../../app/README.md#research) · [Compare selected papers](../specs/2026-12-01-selected-paper-comparison-design.md) · [Challenge my research idea](../specs/2026-12-01-idea-challenge-design.md)
- The researcher's workflow calls for the closest contrary result, a falsifiable hypothesis, a fair comparison and a stopping rule. The original papers, their versions and the researcher’s own decisions have distinct roles. These are design priorities for this roadmap.
- The public PaperOrchestra CLI documents its raw-materials and template inputs. The authors describe a writing pipeline that can also search for literature. [Upstream CLI](https://github.com/google-research/paper-orchestra/blob/main/paper_writing_cli.py#L24-L48) · [Authors’ project page](https://yiwen-song.github.io/paper_orchestra/)

## Findings ledger

| Observed when the roadmap was proposed | Product implication |
| --- | --- |
| Challenge my research idea starts with a study the researcher already has in mind. | There is room for an earlier action that generates candidate ideas from reviewed findings and routes the chosen one into the existing challenge. [Preset design](../specs/2026-12-01-idea-challenge-design.md) |
| A second comparison replaces the first table and its decisions. CSV carries row provenance, while the original extraction quotes are in the table. | Preserve the reviewed evidence behind an idea before another comparison can replace it. A frozen copy of just the cited cells is a small first release. [Comparison design](../specs/2026-12-01-selected-paper-comparison-design.md) |
| A row can combine its abstract and full-text passages. | Keep the exact quotation and paper identity. Attribute a section, page or version only when it is known for that passage. [Source assembly](../../../app/backend/research/evidence.py) |
| Research agents read within an approved task scope. They cannot run commands or write project files. | Design an explicit handoff to an experiment workspace. Running a study requires its own execution authority and record. [Project boundaries](../../../AGENTS.md) |

## Scope filter

Prioritize work that helps this researcher choose or test an idea. Optional screening decisions, importing a reading list and search-history export can move forward when they unblock an actual review. For a formal systematic review, a record of sources, exact queries, dates, limits and deduplication would move earlier. [PRISMA-S checklist, items 1, 8–9, 13 and 15–16](https://work.cochrane.org/sites/work.cochrane.org/files/uploads/checklist_searches_for_editors_cochrane_work.pdf)

## Object filter

Glossator owns the thread connecting the question, evidence and decisions. Zotero can remain the home for source records, Obsidian for longer-lived idea notes, and the chosen experiment workspace for code, data and raw outputs. Exchange user-selected files or references at each boundary. A researcher can use the idea and experiment stages even if they ultimately write the manuscript themselves.

## Conclusions

| Horizon | Milestone | What the researcher gets | Ready when |
| --- | --- | --- | --- |
| **Now** | **1. Find and review closest work** | Build on existing search, Corpus and Compare. Carry selected papers, contrasting results, quotes, warnings and access limits into an idea brief. | A researcher can point to the passages behind an apparent disagreement, start another comparison, then reopen the first brief and recover those passages. |
| **Now · first release** | **2. Develop ideas from evidence** | From a selected comparison, identify a missing comparison, conflicting result or untested condition. Suggest competing explanations and testable ideas. The researcher can edit, challenge, select or park them. | The selected idea names its closest rival, a prediction that distinguishes them and evidence that would change the decision. When the decisive text is unavailable, the brief proposes a reading check. |
| **Available** | **3. Design the smallest fair experiment** | Turn the chosen idea into a [versioned experiment plan](../specs/2026-12-01-experiment-plans-design.md) with a baseline, comparison units, controls, metric, success and stop criteria, data access and resource budget. | A second reader can say what to run, what outcome favors each explanation and when to stop before seeing a result. |
| **Available** | **4. Run and record the experiment** | Export the frozen protocol to a user-selected workspace and import a [record of the run](../specs/2026-12-01-experiment-run-records-design.md). A notebook or script is the first path. Evaluate Hermes Agent later as an optional runner using that same exchange. | A completed run and a failed run can both be linked to the right protocol. The researcher can trace a reported measurement to its output. Retrying creates a distinct run. |
| **Available** | **5. [Compare prediction with results](../specs/2026-12-01-result-comparison-design.md)** | Put predicted and observed outcomes side by side. Record uncertainty, deviations and negative findings. Choose to advance, narrow, repeat or stop. | A null or inconclusive result can send the researcher back to the literature or protocol, with the earlier hypothesis, result and reason still visible. |
| **Current build · paragraph audit** | **6. Write and audit the paper** | Export a [writing packet](../specs/2026-12-01-writing-packet-design.md) for a reviewed run. Use the [paragraph audit](../specs/2026-12-01-manuscript-paragraph-audit-design.md) to trace a draft to paper passages and experimental outputs. Evaluate the PaperOrchestra handoff later. | For a draft containing a prior-work claim and a numerical result, the author can recover the source passage and the originating run. A newly introduced citation or unsupported number is flagged for review. |

```mermaid
flowchart TD
    A["Search and compare closest work"] --> B["Identify gaps and generate candidate ideas"]
    B --> C{"Challenge the chosen idea"}
    C -->|Needs evidence| A
    C -->|Worth testing| D["Design the smallest fair experiment"]
    C -->|Already answered| P["Park with a reason"]
    D --> E["Run in an approved workspace · notebook first, Hermes optional later"]
    E --> F["Compare prediction with result"]
    F -->|Revise explanation| B
    F -->|Revise protocol| D
    F -->|Ready to report| G["Draft with PaperOrchestra or another writing tool"]
    G --> H["Author checks claims, citations and numbers"]
```

### First release

Add **Develop research ideas** to a reviewed Evidence comparison. Save one editable, task-local **idea brief** with the question, the selected evidence as reviewed, the candidate ideas and the researcher’s decision. Keep assistant suggestions labeled. For each candidate, record the strongest challenge in the papers examined, an alternative explanation, a discriminating prediction and the next check. Allow “insufficient evidence” or “already answered” as successful outcomes. Reuse the existing **Challenge my research idea** workflow for a deeper literature check.

An omitted detail in an abstract is a reason to retrieve the full text. A candidate gap should describe what remains unresolved **within the sources examined**. The brief should show the databases, terms and search dates Glossator actually recorded, together with any coverage or access limits. Save the retraction status seen at review time and show any subsequently known warning alongside it.

**Illustrative example.** Suppose two paper-title search tools report different success rates on misspelled queries. One explanation is that their spelling correction differs. Another is that one evaluation contains easier queries. The brief proposes testing both tools on the same held-out queries with spelling correction switched on and off, measuring how often the intended paper appears in the first ten results. If a closer paper already ran that comparison, the researcher can park the idea and keep the reference that settled it. The example uses no actual paper or experimental result.

### Optional Hermes experiment runner

Once a protocol and run record can make the round trip, compare Hermes with the researcher’s usual notebook on one short offline analysis. Include an intentionally failed input. A Hermes integration earns its place if it reduces hands-on steps, reproduces the expected metric and returns a diagnosable failure. Record the protocol, dataset, code, settings and any Hermes skill version with each result. Execution requires the researcher’s separate approval in the chosen workspace. Glossator’s literature agents stay read-only. [Hermes tools](https://hermes-agent.nousresearch.com/docs/user-guide/features/tools)

### PaperOrchestra handoff

Create a user-reviewed raw-materials folder with `idea_sparse.md` and `experimental_log.md`, using the CLI’s default filenames. Populate the log from recorded runs, including failures and deviations. The researcher separately selects a LaTeX template. Supply verified BibTeX, selected figures and the claim-to-evidence map as companion files for the author. The first integration milestone is a portable packet the researcher can inspect. A later adapter can offer a separate launch after its data, provider and permission requirements are confirmed. [PaperOrchestra CLI](https://github.com/google-research/paper-orchestra/blob/main/paper_writing_cli.py#L24-L48) · [Upstream usage](https://github.com/google-research/paper-orchestra#usage)

## Next steps / Risks

1. **Test the decision before building the runner.** Use one prepared four-paper fixture and a 30-minute researcher walkthrough. Include a plausible disagreement, a close prior result that resolves one proposed gap, and an abstract with missing detail. Compare the current Evidence-to-chat workflow with the proposed brief. Observe whether the researcher finds the prior result, rejects or narrows the weak idea, and leaves with a test that distinguishes the surviving explanations. Time and fixture size are proposed limits.
2. **Check continuity.** Start a new comparison and restart the app. The brief should still open with the original excerpts, correction, decision and next check, with zero additional model calls. This is the first release gate.
3. **Choose one experiment environment from actual use.** For the first protocol-to-result trial, select one researcher-owned offline analysis or simulation and agree on the manifest together. Review a failed run as well as a completed one. Environments that need people, physical equipment or specialist approvals need their own protocol.
4. **Validate the writing handoff with a finished study.** Compare the packet with one author-checked figure, one negative finding and a cited prior result. Keep unknown versions, absent files and unsupported draft claims visible. The roadmap proposes these trials. Their outcomes and the value of direct integrations remain open.
