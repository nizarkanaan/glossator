# Glossator project guidance

This repository contains Glossator, a native Mac application in `app/` for research questions answered from scholarly sources. Claude and Codex (Gemini later) run as agents under one Orchestrator, which proposes teams of read-only subagents on mixed providers that run in parallel. Glossator is research only: Code mode (projects, code tasks, writing subagents, review and merge) was removed on 2026-11-30, and git history keeps it.

Keep native, backend and UI code under `app/`, tests under `tests/`, and development run data under ignored `workspace-data/`. App user data belongs in its Application Support directory. See `app/README.md`. The sample project stays read-only input that is never accessed: never modify, check out or run it. Preserve existing source edits. Do not merge a branch into main without the user accepting it.

## Agents and teams (multi-provider, approved 2026-11-15)

The plan `docs/design/plans/2026-11-15-multi-provider.md` and its contracts in `docs/design/specs/multi-provider/` (with the kept parts of `docs/design/specs/agentic-spaces/`) define the agent machinery. Where they describe projects, write access, task branches or merge, that part was removed with Code mode. Ask the user before changing any frozen shape.

- **One task type.** Every task is a research question: a conversation with the Orchestrator agent.
- **Teams need approval.** The Orchestrator proposes a team: role, brief, provider and model per subagent. The roles are researcher, reviewer, writer and citation checker, and every member only reads. The user's per-role routing defaults apply unless the Orchestrator suggests otherwise with a reason. Nothing runs until the user approves the team, edits included. Edits invalidate the proposal.
- **Read only.** Every session runs in its own empty scratch folder (`research-runs/<task_id>` in app data). Agents never run commands or change files: Codex command and file-change requests are refused and audited, and Claude sessions get no built-in tools, only Glossator's own tools through the MCP bridge.
- **One scope approval per task.** Inside the scope agents act without asking; outside it, that task alone pauses and asks (Allow once, Add to scope, Deny). The scope sets the research sources, web search and the time limit. MCP tools other than Glossator's own always ask.
- **Always deny:** credential files and the Keychain (the sandbox may not block every read; see the contracts), sandbox or approval bypass modes (never Codex `danger-full-access` or `--dangerously-bypass-approvals-and-sandbox`, never Claude `bypassPermissions`), privilege escalation, commands, file writes, Glossator's own app data, and an agent editing its own scope, budget or team.
- **Many tasks at once.** Up to 4 agent runs in parallel by default (changeable); subagents each take a run slot.
- **Providers use the user's own sign-ins.** Codex signs in to an app-owned `CODEX_HOME`; Claude uses the user's `claude` sign-in. Gemini waits for the user's choice (`agy` with a Google account for read roles, or a paid API key). Real sign-ins and real model calls during development need the user's explicit approval at the time.

Kept: an approval binds the exact scope and team, enforced at the execution boundary; no automatic retries or resumes after failure or restart; a full append-only audit trail; the provider-independent UI. Routine tests use fake CLIs and fake runtimes, never personal app data or the user's accounts.

**Saved state from older versions keeps loading.** `state.json` keeps its `projects` key and the v1/v2/v3 migrations. Projects, code tasks and earlier-mode rows stay on disk byte for byte and are never shown, run or deleted. Saved routing that names `implementer` or `tester` drops those roles and keeps the rest. Scope documents keep every top-level key (`projects: []` included), because saved approvals bind to the digest.

## Research (approved 2026-11-19)

The plan `docs/design/plans/2026-11-19-research-workspace.md` and its contracts in `docs/design/specs/research/` define the research tools.

- **Research sources with the user's own keys.** Semantic Scholar, OpenAlex, arXiv, Crossref and Unpaywall first; more sources later through the same module shape. Keys and contact emails live only in the macOS Keychain (service `app.glossator.research`) through the Swift bridge. They never reach agents, the UI, logs, audit, events, state, cache files or git.
- **Only the backend calls research APIs**, over https to each source's fixed hosts. Agents get read-only research tools through Glossator's MCP bridge, every call is decided by the task scope's `research` sources (allow, ask or off) and audited without its query text, and all results are untrusted content rendered as text.
- **Citations are checked, not trusted.** The deterministic citation checker reports each reference as verified, mismatch, not found, retracted or unchecked. Agents must not cite papers they did not retrieve, and must run it before an answer that cites papers. Nothing claims verification the checker did not report.
- **Outputs stay in app data.** A task's report, verified BibTeX and evidence table are saved in app data and leave it only through a user-driven save panel.
- Routine tests use recorded fixtures and fake HTTP, never the network. Live calls with the user's keys need the user's approval at the time. Research calls cost no tokens; show call counts, never money.

## Token budgets

Every task-owned model call, the Orchestrator's and every subagent's, passes the per-task budget gate (`app/backend/budget.py`) before it starts. New tasks have no token limit unless one is set (the user asked on 2026-11-20 never to be asked for one); usage is still recorded. One budget covers a task and all its subagents; each provider's usage is charged by its own rule from the provider registry. Budgets are tokens only; never show or imply money. Account usage limits may be shown, but only as the provider reports them (percent used, limit status, reset time) and with the time of the reading; never estimate or fill in a limit the provider did not report (user decision, 2026-11-20; see `docs/design/specs/2026-11-20-usage-limits-design.md`). The budget is part of the task scope. See `app/README.md#token-usage`.

## Product boundaries

- Each installation belongs to one person and runs on their own machine.
- Do not introduce lab membership, invitations, a hosted multi-user service, or shared provider credentials without a new request.
- Keep the UI provider-independent: every provider goes through the registry and the runtime adapter API.
- Do not imply a consumer subscription includes arbitrary third-party API access. Verify supported authentication before implementing it.
- Keep private data and credentials out of git. Store credentials in the macOS Keychain or the provider's own store.
- Approval must bind to an exact proposed action and scope. Edits invalidate an approval. The approved objects are the task scope and each team.

## Design

Keep accessible controls, light/dark appearance and responsive layout down to 320px wide. Avoid decorative activity that implies real agent work. Use only the CSS variables in `app/ui/desk.css`. The dated specs under `docs/design/specs/` record the current screens (split reader, sidebar, report reader, corpus, claim check, evidence table, Simple chat view). Write new design specs to `docs/design/specs/` and implementation plans to `docs/design/plans/`, named `YYYY-MM-DD-<topic>`.

## Engineering conventions

Use `glossator/` for new branch names, following the user's naming preference. No `claude/` branch names and no AI co-author trailers in commits.

Shared files (`service.py`, `scheduler.py`, `index.html`, `app.js`, `main.swift`) have one owner at a time when work runs in parallel; a stream that needs a change outside its files, or to a frozen contract, asks first. Routine tests use fake CLIs and a fake runtime; never the user's real accounts.

Read docs/engineering.md before implementing or debugging. Keep changes focused and follow the dependency boundaries there. Reproduce bugs and trace their cause before editing; use meaningful regression coverage for behavioral fixes. Verify the affected behavior and report actual results, including anything untested. Do not create speculative framework layers, empty application directories, or shared utilities without a concrete use.

Tests: `python3 -m unittest discover -s tests -q` and `node tests/ui/run-ui.cjs` (every browser suite) or `node tests/ui/run-ui.cjs <suite>`. A browser suite passes when it prints its `{"suite":…}` line.

The conventions incorporate ECC coding/design/verification guidance and Superpowers debugging/test-first/verification workflows; docs/engineering.md records the sources and adaptations. When installed, read and apply the relevant skill for the task. Keep the repository understandable and usable without requiring contributors to install those plugins. Do not claim skill compliance or successful verification merely because this guidance exists.
