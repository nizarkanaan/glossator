# Glossator

**Literature reviews you can audit.** AI agents search the scholarly databases and write the review. The databases check every citation, and a model from a different company checks every claim.

Glossator is a Mac app for researchers who want AI help with the literature but cannot afford a fabricated citation. It runs on your own Mac with your own Claude Code and Codex sign-ins.

## Why Glossator

- **Citations checked against the record.**
  - Every reference is looked up in Crossref, OpenAlex, Semantic Scholar and arXiv.
  - Each one is marked verified, mismatch, not found, retracted or unchecked.
  - The check is code that compares the reference with the databases' records. No model gives an opinion.
- **Claims judged by a rival model.**
  - **Check claims** gives every cited sentence in the report to a model on the other provider. A Claude-written report is judged by Codex, and a Codex-written one by Claude.
  - The judge reads the cited paper's abstract and, when an open-access copy exists, the most relevant passages of the full paper.
  - Every verdict must quote the source word for word. A quote that is not in the source is rejected.
- **Two extractors, disagreements first.**
  - The evidence table is filled twice, by Claude and by Codex, and neither sees the other's values.
  - **Needs you** shows disagreements and numbers both models agreed on. Open a number to check its quotes and confirm or correct the value.
  - The CSV includes your chosen value and its decision status. Both original extractions stay available in the app.
- **You approve everything.**
  - You approve each task's scope: which sources agents may use, and whether a call asks you first.
  - You approve every team of subagents before it runs.
  - Agents only search and read. They never run commands or change your files.
  - Your research keys stay in the macOS Keychain and never reach an agent.

## What a task gives you

- **`report.md`:** the review, with each `[n]` linked to its reference and each reference marked with its citation verdict.
- **`references.bib`:** BibTeX for the references the checker found in the databases. Mismatches are marked, and retracted, missing or unchecked references are left out with a note.
- **`evidence.csv`** includes your decisions, each field’s status, the paper identifier, its known retraction status and the type of text available for extraction.
- **The corpus:** every paper the agents found, duplicates merged, each with its verdict.

## Requirements

- An Apple Silicon Mac with macOS 13 or later, the Xcode command-line tools, and Python 3.9 or later.
- Claude Code or Codex, installed and signed in; research needs at least one. The claim check and the evidence table need both, because one provider checks the other.
- Optional: free keys or a contact email for Semantic Scholar, OpenAlex and Crossref, which give a larger allowance. Unpaywall's open-access full text needs your email address. arXiv needs nothing.

## Quick start

Build the app from source and open it:

```sh
git clone https://github.com/nizarkanaan/glossator.git
cd glossator
python3 scripts/build-macos-app.py
open dist/Glossator.app
```

Then:

1. Under **Settings → Providers**, sign in to Claude Code, Codex or both.
2. Under **Settings → Research sources**, add any keys or email you have. This step is optional.
3. Choose **New research question**, pick **Literature review**, and enter your topic.
4. Choose **Review scope**, then **Create task**, then **Approve scope**, and send the question.
5. Approve the team the Orchestrator proposes, and answer any question the agents ask you.
6. When the report is saved, open the **Report** tab and choose **Check claims**. Open the **Evidence** tab to fill the evidence table.

## Using Glossator

**New research question** offers five starting points.

- **Open question** for a question in your own words.
- **Literature review** for an overview of a topic.
- **Related work** for a section based on your topic or your paper's title and abstract.
- **Challenge my research idea** to compare a proposed study with prior work. Enter the idea and the earlier result that would make you change or drop it.
- **Verify my references**, for a bibliography you paste.

**The sidebar** lists your questions under **Needs you**, **Working** and **Done**, each with its state in words.
- **Right-click** a question, or press Shift+F10 on it, to open, stop, archive, restore or delete it.
- **Running now** shows every task that is working, with its subagents under it.
- **Usage** shows Claude Code's and Codex's usage limits as each provider reports them, with the time of the reading.

**A task** is a conversation with the Orchestrator.
- It answers directly or proposes a team, for example a researcher and a citation checker, on either provider.
- A subagent's **Open** shows its own conversation, and **Back** returns to the task.
- **Simple** shows your messages, the replies and anything that needs you. Each turn's agent work folds into one line you can open. **Detailed** shows every step.

**The split reader.** In a wide window a task opens as a split reader: the conversation on the left, and resizable tabs on the right. **Focus** gives the tabs the whole window.
- **Report:** the saved report with its citation verdicts, and **Check claims**.
- **Corpus** lists the papers the agents found. Select up to 50 and choose **Compare selected papers** to build an evidence table with one row per paper, in the order you selected them.
- **Evidence:** the two-extractor table. **Needs you** shows the cells to decide; then export.
- **Develop research ideas** opens from Evidence. Save a question with up to four comparison cells, ask the Orchestrator for competing hypotheses, and record the idea you want to advance, narrow, park or stop. Reopen the brief after changing the table.
- **Plan experiment** opens from a saved idea brief. Write the smallest fair test, review an optional assistant draft, and freeze a version with its prediction and stopping rule. You can reopen it or save a revision before you run the study.
- From a frozen version, export a run file to your experiment workspace. Return a completed or failed attempt to that version, with each measurement linked to its output reference.
- **Compare prediction with results** puts a run's observations beside its frozen prediction. Record your assessment and the reason to advance, narrow, repeat or stop. Each attempt keeps its own decision history.
- **Export writing packet** saves the reviewed idea, experiment log and evidence map together. The map connects literature findings to paper passages and measurements to their original outputs.
- **Audit a manuscript paragraph** in the Report tab checks draft sentences against a selected writing packet. Read the recorded passage or measured output beside the sentence and inspect any change in wording, method or quantity that needs review.
- **Scope and outputs:** the task's scope, `report.md`, `references.bib` and `evidence.csv`.

**Reports and costs.** Only a finished report, with a title and a numbered References list, can become `report.md`. Research requests are counted per source, never priced.

See [Research](app/README.md#research) for the details.

## Status

Glossator is a native Mac development app. It is ad-hoc signed and built from source, and it is not a notarized download. The app is tested with recorded source replies and fake agents, and live research runs began in November 2026. Gemini, a notarized download and other platforms are future work.

## Your data

Each person installs Glossator on their own Mac and uses their own provider sign-ins and research keys. Sharing the app does not share your tasks, credentials or usage allowance.

- Tasks, events, the audit log and research outputs live in `~/Library/Application Support/Glossator`. Research keys and emails live only in the macOS Keychain.
- Claude Code and Codex each run on your own sign-in. Model use counts against your own accounts, and Glossator shows tokens, never money.
- Subscription authentication must be verified against each provider's supported integration path. API access is a separate billing path. Glossator promises neither subscription coverage nor unlimited usage.

## Design notes

- [Engineering and debugging conventions](docs/engineering.md)
- [Research tasks, sources and tools](docs/design/specs/research/)
- [Split reader](docs/design/specs/2026-11-20-split-reader-design.md), [sidebar](docs/design/specs/2026-11-20-sidebar-modes-design.md) and [archive and delete](docs/design/specs/2026-11-20-archive-delete-design.md)
- [Task corpus](docs/design/specs/2026-11-20-task-corpus-design.md), [report reader](docs/design/specs/2026-11-20-report-reader-design.md) and [saving only finished reports](docs/design/specs/2026-11-20-save-report-design.md)
- [Claim check](docs/design/specs/2026-11-20-claim-check-design.md), [full text for it](docs/design/specs/2026-11-20-claim-fulltext-design.md) and [two-agent evidence table](docs/design/specs/2026-11-20-evidence-table-design.md)
- [Develop research ideas from evidence](docs/design/specs/2026-12-01-evidence-idea-briefs-design.md)
- [Plan an experiment from a chosen idea](docs/design/specs/2026-12-01-experiment-plans-design.md)
- [Return results from a notebook or script](docs/design/specs/2026-12-01-experiment-run-records-design.md)
- [Simple chat view](docs/design/specs/2026-11-27-simple-chat-view-design.md) and [provider usage limits](docs/design/specs/2026-11-20-usage-limits-design.md)

The specs under `docs/design/` are dated design records; some describe the removed Code mode and are kept as history. [docs/README.md](docs/README.md) maps the whole folder.

## Contributing

Suggestions and contributions are welcome. Open an issue to discuss an idea first, and see [CONTRIBUTING.md](CONTRIBUTING.md) for building, testing and conventions.

## License

[MIT](LICENSE). Third-party files keep their own licenses; see [docs/third-party](docs/third-party/README.md).
