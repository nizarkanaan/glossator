# Glossator

A Mac app that answers research questions from scholarly sources, with every citation checked.

*Formerly Interspace. On first launch, the app moves your data from `~/Library/Application Support/Interspace` to `~/Library/Application Support/Glossator` and carries over saved research keys.*

**Status: native Mac development app.** Launch `dist/Glossator.app` after [building](app/README.md#developer-build).
- **Agents.** Claude Code and Codex run as agents under one Orchestrator; Gemini comes later. Every task is a research question: a conversation with the Orchestrator, which can propose a team of subagents on mixed providers. You approve each team before it runs.
- **Read only.** Agents search and read. They never run commands or change your files; Glossator itself saves each task's report, bibliography and tables in its own data folder.
- **Sources.** Semantic Scholar, OpenAlex, arXiv, Crossref and Unpaywall, with keys you enter yourself.
- **Checked citations.** A deterministic citation checker reports each reference as verified, mismatch, not found, retracted or unchecked, and every saved report can be checked claim by claim against its sources.

Glossator used to have a Code mode for coding tasks in project folders. It was removed; git history keeps it. Projects and code tasks saved by older versions stay in your saved state, untouched, and are not shown.

Suggestions and contributions are welcome: open an issue to discuss an idea first.

## Mac app

Double-click `dist/Glossator.app` and sign in to your providers under **Settings → Providers**. The app opens on **Research**, the list of your research questions.
- **New research question** starts a task: an open question, a **Literature review**, **Related work**, or **Verify my references** for a bibliography you paste.
- Your questions are listed in the sidebar under **Needs you**, **Working** and **Done**, each with its state in words.
- **Right-click** a question, or press Shift+F10 on it, to open, stop, archive, restore or delete it.
- **Running now** shows every task that is working, with its subagents under it.

**Usage** at the bottom of the sidebar shows Claude Code's and Codex's usage limits as each provider reports them, with the time of the reading.

**A task, step by step.** Review the task's scope (which sources agents may use, and whether each call asks you first), create the task, approve the scope, then send your question. The Orchestrator answers directly or proposes a team, for example a researcher and a citation checker. Approve the team, follow the subagents as they work, and answer any question they ask you. A subagent's **Open** shows its own conversation, and **Back** returns to the task.

**Research sources.** Under **Settings → Research sources**, add your own free keys or contact email for Semantic Scholar, OpenAlex, Crossref and Unpaywall; arXiv needs none. They stay in your Mac's Keychain and never reach agents.

In a wide window a research task opens as a split reader: the conversation on the left, and resizable tabs on the right. **Focus** gives the tabs the whole window.
- **Report.** The saved report, with each `[n]` linked to its reference and each reference marked with the citation checker's verdict. **Check claims** has an independent model, on the other provider, judge whether each cited source supports its sentence. It reads the abstract and, when an open-access copy exists, the most relevant passages of the full paper.
- **Corpus.** Every paper the agents found, with duplicates merged and each one's verdict.
- **Evidence.** A table that Claude and Codex fill in separately. Cells show where they agree and where they disagree, and numbers are flagged to check. You decide the disagreements and export the result as CSV.
- **Scope and outputs.** The task's scope, `report.md`, `references.bib` and `evidence.csv`.

Only a finished report, with a title and a numbered References list, can become `report.md`. Research requests are counted per source, never priced.

Everything above is tested with recorded source replies and fake agents. Live runs inside the app have only just started. See [Research](app/README.md#research).

## Your data

Each person installs Glossator on their own Mac and uses their own provider sign-ins and research keys. Sharing the app does not share your tasks, credentials or usage allowance.

- Tasks, events, the audit log and research outputs live in `~/Library/Application Support/Glossator`. Research keys and emails live only in the macOS Keychain.
- Claude Code and Codex each run on your own sign-in. Model use counts against your own accounts, and Glossator shows tokens, never money.
- Subscription authentication must be verified against each provider's supported integration path. API access is a separate billing path; Glossator promises neither subscription coverage nor unlimited usage.

## Design notes

- [Engineering and debugging conventions](docs/engineering.md)
- [Research tasks, sources and tools](docs/superpowers/specs/research/)
- [Split reader](docs/superpowers/specs/2026-11-20-split-reader-design.md), [sidebar](docs/superpowers/specs/2026-11-20-sidebar-modes-design.md) and [archive and delete](docs/superpowers/specs/2026-11-20-archive-delete-design.md)
- [Task corpus](docs/superpowers/specs/2026-11-20-task-corpus-design.md), [report reader](docs/superpowers/specs/2026-11-20-report-reader-design.md) and [saving only finished reports](docs/superpowers/specs/2026-11-20-save-report-design.md)
- [Claim check](docs/superpowers/specs/2026-11-20-claim-check-design.md), [full text for it](docs/superpowers/specs/2026-11-20-claim-fulltext-design.md) and [two-agent evidence table](docs/superpowers/specs/2026-11-20-evidence-table-design.md)
- [Simple chat view](docs/superpowers/specs/2026-11-27-simple-chat-view-design.md) and [provider usage limits](docs/superpowers/specs/2026-11-20-usage-limits-design.md)

The specs under `docs/superpowers/` are dated design records. Some describe the removed Code mode and are kept as history.

Gemini, notarized distribution and other platforms remain future work.

## License

[MIT](LICENSE). Third-party files keep their own licenses; see [docs/third-party](docs/third-party/README.md).
