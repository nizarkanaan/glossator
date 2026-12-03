# Glossator Mac app

Launch `dist/Glossator.app` with a double-click. It opens its own native window; no HTML file, browser tab or local web server is required. The backend starts and stops with the application.

**Status (2026-11-30): a research app.** Claude Code and Codex run as agents under one Orchestrator; Gemini comes later.
- **Every task** is a research question: a conversation with the Orchestrator. It answers directly, or proposes a team of subagents on Claude and Codex that you approve before anything runs.
- **Read only:** every agent only searches and reads. Agents never run commands or change files.
- **Research:** scholarly sources with your own keys, a corpus of found papers, a citation checker, a report reader, a claim check and a two-agent evidence table. See [Research](#research).
- **Removed:** Code mode (projects, code tasks, writing subagents in their own copies of a project, review and merge) and the Earlier work viewer on 2026-11-30, and earlier the Read-only review and Fix & test (Python) modes, project sources, Workspace advice, the Observatory, project conversation and connected apps. Git history keeps them. What older versions saved for them stays in `state.json`, untouched, and is not shown or run.
- **Verification.** The automated suites run offline with fake providers and recorded source replies. A live idea-brief trial on December 1, 2026, used four extracted cells from two published papers. The brief identified different outcome measures and proposed a reading check that the original results tables could answer. The reviewer also corrected an unsupported description of a baseline. [Trial findings](../docs/design/specs/2026-12-01-evidence-idea-briefs-design.md#live-paper-comparison)

## Tasks

**Sidebar.** The app opens on **Research**, the list of your research questions with the provider and model each one runs on.
- **New research question** starts a task.
- **◀** collapses the sidebar to a narrow **☰** rail, and **☰** opens it again. **⌘\** does the same on a Mac (Ctrl+\ elsewhere) unless you are typing in a field. Glossator remembers the choice. While it is collapsed, **☰** shows how many tasks need you (a question, a scope change or a team to approve), for example **☰ 2**.
- Your tasks are grouped under **Needs you**, **Working** and **Done**, each with its state in words: Approve the team, Answer a question, Working, Report ready, Stopped after an error. Subagents are listed under their task, not here.
- **Research** at the bottom of the sidebar opens the Research list again. **Running now** shows every running task as a column, with its subagents as rows under it.
- **Usage** shows each provider's usage limits as the provider reported them during its latest run (percent used, status, reset time), with the time of the reading. It updates only while an agent of that provider runs.

**Task actions.** Right-click a task, or press Shift+F10 or the context-menu key on it, for **Open**, **Stop** (while it works), **Archive** or **Restore**, and **Delete…**.
- A task that is working, or waiting on you, can't be archived or deleted until you stop it.
- **Archived tasks** move to a closed **Archived** list at the bottom of the sidebar, and you can restore them.
- **Delete** is permanent, and asks first. It removes the task, its subagents, its conversation, its report, corpus and other outputs, and its scratch folder.

**Settings → Providers** shows each provider's sign-in state, starts a sign-in or shows the command to run, and sets the default provider for each role (Orchestrator, researcher, reviewer, writer, citation checker). Every role only reads. Each role has a Model and an Effort dropdown. Claude lists claude-sonnet-5-5, claude-opus-5-5, claude-haiku-5-5 and claude-fable-5-2, with efforts low to max; Default runs low. Codex's models and efforts come from your signed-in account. If Codex is signed out or does not answer, you type the model instead. Codex's Default effort is the Codex CLI's own default. A saved model your account no longer offers shows as "(not available)", and Save warns about it. A team member takes its role's effort only on the role's provider and model, so changing a member's model resets its effort to Default.

**New research question** starts an Orchestrator conversation (see [Research](#research)):
1. Pick a preset and write your question, or paste the references to check. The title comes from your question unless you type one. The Orchestrator uses your default provider, model and effort unless you change them here; the form has the same Model and Effort dropdowns.
2. Review the task scope, then choose **Create task**.
3. Approve the scope on the task, then send the first message, which waits in the composer.

**Teams.** When the Orchestrator wants help, it proposes a team. Each member has a role, a brief, a provider and a model (a dropdown on the team card), and only reads. A member that differs from your defaults shows the Orchestrator's one-line reason. You can change any member's provider, model and brief, or remove members. Nothing runs until you choose **Approve team**; **Decline** can carry a note back to the Orchestrator.

**Subagents.** Approved members run in parallel, each in its own empty scratch folder, and its card on the task shows its state, tokens and latest activity. **Show activity** opens its full stream. Subagents never appear as separate tasks in the list; **Running now** groups them under their task. Inside a subagent opened from its card, **Back** names its task and returns to it where you left it, with focus on the button that opened the subagent.

Inside the scope an agent acts without asking. Outside it, that task alone pauses and asks: Allow once, Add to scope, or Deny. Commands and file changes are always refused, without asking: a Codex session that tries one gets a denied card in the conversation and an entry in the audit log. Up to 4 agent runs work at once, subagents included; further runs queue.

## Research

A **research question** is the only kind of task: agents search scholarly sources, follow citations, and write a report. The app keeps track of every paper they found, lets you check every cited claim, and fills an evidence table with two independent models.

**Sources.** Semantic Scholar, OpenAlex, arXiv, Crossref, Unpaywall, DBLP, PubMed, Europe PMC and IEEE Xplore. **Settings → Research sources** lists each one with what it needs, its status, **Test**, **Remove** and a link to get a free key:
- Semantic Scholar, OpenAlex and PubMed: an optional API key, which raises your allowance.
- IEEE Xplore: a required API key.
- Crossref: an optional email; Unpaywall: a required email. The email goes to that service with each request, as the contact address it asks API users for.
- arXiv, DBLP and Europe PMC: nothing to enter.

Keys and emails are your own. They are kept in this Mac's Keychain, are never shown again after you save them, and never reach agents, logs, events or git. Research calls use no tokens; each task shows, per source, the requests it sent and the answers that came from the cache, never money.

**Starting a question.** Choose **Open question**, **Literature review**, **Related work**, **Challenge my research idea** or **Verify my references**.

For **Challenge my research idea**, enter the study you propose and the earlier result that would change your mind. Preview the message, review and approve the scope, then send. The prompt asks the Orchestrator to compare the closest papers' settings, baselines and outcomes, quote the evidence it could read, and identify one next check. You can record your decision in the conversation.

**Scope**

- The scope has research sources only: no files, commands or network. **Edit scope** changes the sources, web search and the time limit.
- Each source is **Allow**, **Ask** (each call waits for you) or **Off**.
- **Open-access full text** is a separate permission for downloading free copies of papers from publishers' own sites. New research tasks have it on **Ask**; for an older task, add it in **Edit scope**.
- Every team member only reads.

**The split reader.** In a window 1100px or wider, a research task shows the conversation on the left and the results on the right. Drag the divider, or use its arrow keys, to resize them; double-click it to reset.
- **Report.** `report.md` at reading width.
  - **Audit a manuscript paragraph** is available even before the task has a report. Choose a writing packet ZIP and paste draft text. Each finding displays a reason and any matching paper passage or output reference. You can edit and recheck the paragraph using the same ZIP. [Paragraph audit](../docs/design/specs/2026-12-01-manuscript-paragraph-audit-design.md)
  - Each `[n]` links to its reference, and each reference shows the citation checker's verdict: Verified, Retracted, Not verified, Not checked, or Not found by the agents (possibly cited from memory).
  - **Check claims** splits the report into cited sentences and asks the Orchestrator for an independent checker on the other provider. The checker judges each sentence against the cited paper's abstract and, when an open-access copy exists, its most relevant passages: Supported, Partly, Not supported or Can't tell.
  - Each verdict carries a reason and a quote, and the quote must appear in the source. Citations take their verdict's colour, and **Claims to look at** lists the problems first.
- **Corpus.** Every paper the agents and subagents found, with duplicates merged, and each one's verdict and where it was found. Use the checkboxes to select up to 50 papers across searches, filters and sort orders. **Compare selected papers** opens the Evidence tab so you can review the titles and choose columns. If a table already exists, **Replace table and fill** replaces its rows and decisions. **Cancel** returns to your selection.
- **Evidence.** Choose preset or custom columns for papers you selected in Corpus, papers cited in the report, or every checked paper.
  - **Fill table** asks for two extractors, one on Claude and one on Codex. Each fills the table alone, with a quote for every value.
  - The table fills the pane. Each cell shows its value and a short status word: **Agree**, **Check**, **Disagree**, **Not reported**, **Waiting** or **Decided**. The longer wording ("Agree, check the number", "Decided by you") is in the cell details. A disagreement shows both values on two lines, "Claude: x" and "Codex: y". Papers are labelled like "Zhang et al. 2022"; hover for the title. **Needs you** filters to what needs a decision.
  - Click a cell or press Enter to inspect each extraction and its quote. For a flagged number, confirm the value or enter a correction. For a disagreement, choose an extractor's value or type your own. The original extractions remain visible alongside your decision. **Undo** restores the original status.
  - **Export CSV** saves each field’s chosen value and status. Each row also includes a **Paper ID** (DOI, arXiv, Semantic Scholar or OpenAlex when available), **Retraction status** and **Source type**. A verified citation can still have an unknown retraction status. Source type records whether extractors had an abstract or full-text passages, found no readable text, or have yet to examine the paper. Older rows with insufficient information show “unknown”.
  - **Develop research ideas** lets you save a question with one to four cells that contain an extraction or your own decision. Each brief keeps the selected values, quotations, corrections and paper identities as reviewed. You can reopen it after replacing the comparison or restarting Glossator.
  - Choose **Generate ideas** to send the selected evidence to the task’s Orchestrator under its approved scope and token budget. Review the assistant’s suggestions, write your chosen idea or next reading check, and save your decision. Saving and reopening a brief are local actions.
  - To test your chosen idea against earlier work, open **Challenge chosen idea**, describe a result that would change your mind, and select **Send challenge**. The challenge continues in the same research conversation.
  - Save your chosen idea in the brief, then open **Plan experiment**. Record a fair baseline, comparison units and controls, a prediction, a measure of success, a stopping rule, and a data and resource budget. **Save draft** keeps partial work. **Draft with assistant** offers suggested fields for review under the task’s approved scope. **Freeze version** preserves the completed protocol. You can revise it later and read both versions.
  - Expand the frozen version and select **Export run file**. Save it beside your notebook or script, fill in the run outcome, and use **Import run record** on that same version. **View runs** shows completed and failed attempts with their output references. Export a fresh file for each retry. [File format and notebook example](../docs/design/specs/2026-12-01-experiment-run-records-design.md)
  - In **View runs**, select **Compare prediction with results** on one attempt. Read the frozen prediction and stopping rule alongside the reported measurements and their output references. Assess the prediction, choose whether to advance, narrow, repeat or stop, and record why. Each save adds a dated review you can reopen. [Result comparison](../docs/design/specs/2026-12-01-result-comparison-design.md)
  - On the saved review, optionally attach figures or tables under **Figures and tables**, linking each caption to one or more reported measurements, then select **Export writing packet**. Unzip it for the idea, experiment log, evidence map, any attached figures or tables, and eligible bibliography entries. Use the E references to find the reviewed paper passages, M references to find the original measured outputs, and F/T references to trace each figure or table caption to its measurements. [Writing packet](../docs/design/specs/2026-12-01-writing-packet-design.md) · [Figures and tables](../docs/design/specs/2026-12-02-writing-packet-figures-design.md)
- **Scope and outputs.** Status, scope and outputs.

**Focus.** In the split reader (a window 1100px or wider), **Focus** on the results tab row hides the conversation and the sidebar so the results use the whole window. A narrower window has no Focus. **Exit focus** or Esc brings them back (Esc closes an open cell drawer first). If a team, a question or a scope needs you, a banner says so, with **Go to conversation**.

**Simple and Detailed.** The conversation shows **Simple** by default: subagents and teams are one-line rows with **Details ▸**, and an opened card folds back with **Hide details ▾**; a team to approve is a short card with **Approve team**, **Decline** and **Edit team**, and orchestration calls stay hidden unless they fail. Questions for you, approvals and errors always show in full. Switch with the **Simple | Detailed** switch in the conversation header (the current view is filled), or under **Settings → Conversation display**, which also sets **Thinking** and **Paper searches** (Summary, Full or Hidden) and holds the switches **Commands and file changes**, **Citation reports**, **Plans** and **Status notes**.

In a task's conversation, Simple reads as a chat: each turn is your message, one work line for the agents' work, then the reply. The **Running now** view and a subagent's **Show activity** keep the Simple above.
- **The work line** counts what it folded, for example "Searched 3 sources 2 times · 3 papers · saved report.md · 8 steps", and starts with "Working ·" and the newest search while the turn runs. It has **Open** for up to two finished subagents, and **Details ▸** puts the folded steps back in place, in order, followed by **Hide details ▴**.
- It folds ok and running research calls, reasoning, token and settled scope rows, an answered team, subagents that finished cleanly, a citation report with every reference verified, and an interim agent message ("I'll start by searching…") once a later one exists in the same turn. Questions, open teams, errors, failed calls, status rows, scope approvals and subagents that are still running or ended badly never fold.
- **Earlier messages.** In an earlier turn, your message or the reply over 600 characters shows its first lines, then **Show whole message ▾** or **Show whole reply ▾**; **Show less ▴** cuts it again. The newest turn, a reply still being written, and a message still sending or not sent are never cut.
- **Citations.** A citation report with a problem is one warn line, such as "Citations: 2 of 3 verified · 1 mismatch", ending in "retracted: do not cite" when a reference was retracted. **Show citation report ▸** opens a brief card of the problem rows, and on the research task itself **Open Corpus ›** switches to the Corpus tab.
- Beside the switch, a note says how many steps Simple folded ("16 steps folded"). It is hidden in Detailed, when nothing folded, and in Focus. The display settings still decide what shows and is counted; Simple only decides how it is folded.

In a narrower window the same parts are tabs: **Conversation**, **Report**, **Corpus**, **Evidence** and **Details**.

**Reports.** `report.md` changes only when the Orchestrator saves a finished report with `save_report`. The app refuses anything without a title heading and a numbered References list, so a status reply can never replace your report. `references.bib` holds the references the checker verified, marks mismatched ones in a comment, and leaves out not-found and retracted ones.

**Full text.**
- **arXiv papers** are read from arXiv's own pages, under the arXiv permission.
- **Any other open-access copy** is downloaded only with the full-text permission, and only:
  - over https;
  - from public addresses, checked on every redirect;
  - up to 10 MB.

  PDF text is read by macOS PDFKit, and the downloaded file is deleted after reading.

**What is shown.** Research text is always shown as plain text, links appear only for https addresses, and a link's real host is shown after its text.

**Browser end-to-end.** `tests/ui/research-e2e-ui.mjs` drives the real backend (`tests/e2e/research_backend.py`) over JSON lines with fake agent runtimes, research HTTP answered from `tests/research/fixtures/`, and a fake Swift side (an in-memory Keychain and save panel). Run it with `node tests/ui/run-ui.cjs research-e2e-ui`. Screenshots go to `workspace-data/research-e2e/`, or `GLOSSATOR_SHOTS`.

## Connection

The app finds `codex` on PATH or inside the official ChatGPT/Codex Mac app, and checks its sign-in. Claude Code uses your own `claude` sign-in. Credentials stay in each provider's own store; Glossator never reads or copies them.

Model use counts against your own accounts. Returned token counts are displayed. Usage limits are shown only as each provider reports them; money is never shown, and no limit is ever estimated.

## Token usage

New tasks have **no token limit**; you are never asked for one. Each task shows the tokens its model calls used:
- **Codex:** `input + output`.
- **Claude:** `input + cache creation + cache read + output`.
- **A call that reports no counts** is charged its estimate and labelled as estimated.

Tasks saved by earlier versions keep the limit they were created with: a turn that cannot fit is refused, and a run that hits it stops as **Budget exhausted**. Usage is tokens only, and money is never shown.

## Data protection

Tasks, events, usage records, audit logs, research outputs (`report.md`, `references.bib`, `evidence.csv`), each research task's corpus, claim check, evidence table, idea briefs, experiment plans, imported run records and full-text cache, and the research response cache live in `~/Library/Application Support/Glossator`. Research keys and emails live only in the macOS Keychain.

Always refused:
- credential files;
- bypass modes;
- commands and file changes;
- Glossator's own data.

On restart, unfinished runs become interrupted rather than silently resuming. Existing saved state from earlier versions migrates automatically, with backups beside `state.json`; projects and code tasks it holds are kept as they are and never shown or run. Unknown future schema versions fail without overwriting the state.

## Developer build

Requires Apple Silicon macOS 13+, Xcode command-line tools and Python 3.9+, plus Codex and/or Claude Code for agent runs. The current app is a local development bundle, ad-hoc signed; it is not a notarized installer or a self-contained Python distribution.

```sh
python3 scripts/build-macos-app.py
```

This creates `dist/Glossator.app` from source. No personal state, credentials or prior reports are bundled.

The app icon is `app/macos/AppIcon.icns`: the sidebar's orbit mark on an accent-green tile. To change it, edit `scripts/make-app-icon.swift`, then run `scripts/make-app-icon.sh` to rebuild the `.icns`.

For isolated development state, the native executable supports `--data-root /absolute/test/directory`. Do not point that directory inside a source project.

**Tests.** `python3 -m unittest discover -s tests -q` runs the backend tests. `node tests/ui/run-ui.cjs` runs every browser suite in headless Google Chrome (it needs the `playwright` package and Chrome in `/Applications`); `node tests/ui/run-ui.cjs <suite>` runs one, for example `research-task-ui`. A suite passes when it prints its `{"suite":…}` line. No test contacts a provider, a research source or your Keychain.

## License

[MIT](../LICENSE). Third-party files keep their own licenses; see [docs/third-party](../docs/third-party/README.md).
