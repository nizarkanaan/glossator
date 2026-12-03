# Engineering conventions

These conventions apply to Glossator contributors and coding agents. The repository holds the native Mac research app: an AppKit/WebKit shell, a Python pipe backend, and Claude Code and Codex runtime adapters. Prefer the smallest maintainable solution that meets a demonstrated requirement.

## Source guidance and project-specific adaptations

Reviewed against the installed ECC 2.2.3 and Superpowers 7.0.1 guidance on 2026-11-10. The table identifies the source skills; this document is a project-specific adaptation, not a wholesale copy or a claim that all suggested tooling is installed.

| Source skill | Applied to Glossator |
| --- | --- |
| ECC `coding-standards` | Readability, descriptive naming, simple responsibilities, avoiding speculative abstractions, explicit errors, and predictable state updates |
| ECC `frontend-design-direction` | Checkable UI intent, responsive and accessible states, rendered inspection, and recorded evidence |
| ECC `verification-loop` | Build/type/lint/test checks where available, change and secret review, and separate reporting of local checks versus target-environment verification |
| Superpowers `systematic-debugging` | Reproduce and trace the root cause; test one explanation at a time; verify the original failing behavior |
| Superpowers `test-driven-development` | For production behavioral changes, observe a meaningful test fail for the intended reason, make it pass, then refactor while keeping it green |
| Superpowers `verification-before-completion` | Fresh evidence before claiming a fix, passing tests, or completion; explicitly report unavailable checks |

Apply the relevant installed skill when doing that work, and read its current instructions rather than assuming this summary contains every detail. These conventions remain usable by labmates without either plugin installed. User requirements and the actual application stack determine the scope: do not copy a Next.js folder tree into a desktop project, impose a coverage percentage as a substitute for critical-path tests, or treat a text search as a complete security audit. Documentation-only changes do not need a production test scaffold.

## Coding baseline

- Prefer descriptive domain names and small functions with one clear responsibility. Explain non-obvious decisions in comments rather than narrating the code.
- Keep state changes explicit and prefer immutable updates for shared application state. Confine necessary mutation to clearly owned implementation details.
- Use early returns to reduce nesting and named constants for meaningful limits and timeouts.
- Handle errors at the appropriate boundary, preserve useful causes, and surface actionable failures without leaking private data. Do not catch an error merely to discard it.
- Run independent read-only work concurrently when appropriate; preserve ordering for dependent work and consequential writes.
- Measure a performance problem before adding caches, memoization, or a more elaborate architecture.

## Current repository

| Location | Responsibility |
| --- | --- |
| `AGENTS.md` | Entry point, product boundaries, and contributor instructions |
| `README.md` | Status, what the app does, and documentation links |
| `app/macos/` | The native shell (`main.swift`) and the app icon |
| `app/backend/` | The Python backend: state, the request router, scheduler, scope, audit, runtimes and research |
| `app/ui/` | The web UI the shell loads: plain HTML, CSS and JavaScript, no build step |
| `tests/` | Python unit and end-to-end tests; browser suites and their runner in `tests/ui/` |
| `docs/` | Engineering conventions, dated design records in `docs/design/`, and earlier validation notes and spikes in `docs/history/` |
| `scripts/` | Packaging (`build-macos-app.py`) and the app icon |

## Current Mac implementation

`app/macos/main.swift` owns the native shell, the restricted UI bridge and the Keychain and save-panel bridges. `app/backend/service.py` owns local state and the request router. `projects.py` owns `state.json`: loading, the atomic save, backups and the v1/v2/v3 migrations, which keep projects and code tasks saved by older versions readable; they are never shown or run. `tasks.py` owns task records and their validation. `tasks_api.py` owns archive and delete, including the task's scratch folder. `codex_auth.py` owns the Codex connection check and sign-in. `timeutil.py` holds the shared ISO time helpers. `app/ui/index.html` renders state and sends enumerated intentions. `scripts/build-macos-app.py` packages `app/backend` and `app/ui` without user data. Do not add a local HTTP service: the shell uses JSON-lines pipes. See app/README.md for limits.

## Multi-provider boundaries (approved 2026-11-15)

The plan `docs/design/plans/2026-11-15-multi-provider.md` replaces the Agentic Spaces roadmap; connected apps were removed. Interfaces are frozen in `docs/design/specs/multi-provider/`, plus the kept parts of `docs/design/specs/agentic-spaces/` (events, scheduler, scope). Their project, write-access, branch and merge parts were removed with Code mode on 2026-11-30. This table is the ownership map; keep it current.

| Location | Owns |
| --- | --- |
| `app/backend/scope.py` | Scope validation, digest, edits and the pure `decide` policy function (allow, ask, deny) |
| `app/backend/audit.py` | Append-only audit log |
| `app/backend/budget.py` | Per-task token budget gate and ledger; charge rules come from the provider registry |
| `app/backend/scheduler.py` | Concurrent agent runs, per-run cancel and deadlines, queueing, each run's scratch folder (`research-runs/<task_id>`), child runs of a team |
| `app/backend/runtime/` | Provider runtime adapters (`codex app-server`, Claude Code stream-json), the provider registry (`registry.py`, Wave 1A) and the Glossator-owned MCP bridge that carries the Orchestrator's tools |
| `app/backend/orchestrator.py` (Wave 1B) | Orchestration tools, team proposals and approval, child task creation, report collection |
| `app/backend/routing.py` (Wave 1A) | Per-role routing defaults for the four read roles, and their validation (saved unknown roles are dropped) |
| `app/ui/stream.js` | Agent event stream rendering: messages, tool calls, asks, team and subagent cards, research cards |

Dependency rules:

- `scope.decide` is pure: no I/O except path resolution, no clock except the one passed in. Every command, file change, network, web search, MCP and research action of an agent passes through the run context's `authorize`, which writes the audit record before anything runs. Commands and file changes are refused there (no run may write), so the user is never asked to allow one. Fail closed when policy or audit fails.
- Runtimes never call the audit log, the budget or other tasks directly; they go through the run context. They start providers only in sandboxed, approval-requesting modes and pass every setting explicitly. Claude Code runs with no built-in tools (`--tools ""`), so only Glossator's own tools reach it through the MCP bridge; Codex runs with the read-only `glossator-read` permission profile.
- Only the registry names providers. Other modules ask the registry; no hard-coded provider lists.
- The Orchestrator reaches children only through its tools; children never see each other or the Orchestrator's session. Child output reaches the Orchestrator wrapped as untrusted content.
- The UI dispatches enumerated intentions only. It never decides policy, holds credentials or reconstructs a scope or team digest it did not display.
- Still no local HTTP service for the UI. The one allowed exception is the Glossator-owned MCP server that a provider starts, reaching the backend through a private Unix socket in Application Support.

Testing: the scheduler and orchestrator use a fake runtime and a controlled clock; runtimes use the fake Codex and Claude CLIs in `tests/runtime/fixtures/`; the UI uses fixture event streams. Routine tests never contact a model provider or the user's sign-ins. Live checks are separate, explicitly approved steps, reported separately from unit tests.

## Research boundaries (approved 2026-11-19)

Plan: `docs/design/plans/2026-11-19-research-workspace.md`; contracts: `docs/design/specs/research/`.

| Location | Owns |
| --- | --- |
| `app/backend/research/http.py`, `cache.py`, `records.py` | The only research network client (https, per-source host allowlist, caps, rate limits, backoff), the response cache, the normalized paper record and de-duplication |
| `app/backend/research/<source>.py` | One client per source (Semantic Scholar, OpenAlex, arXiv, Crossref, Unpaywall); search, lookup, citations, open-access link, BibTeX, status |
| `app/backend/research/__init__.py` | Source registry and tool dispatch; authorizes each source call through the run context |
| `app/backend/research/citations.py` | The deterministic citation checker; no model calls |
| `app/backend/research/ideas.py` | Snapshots of selected evidence cells and the prompt for generating ideas from them |
| `app/backend/idea_briefs.py`, `app/ui/ideas.js` | Task-local idea briefs, their link to the generation turn, and the researcher's editable decision |
| `app/backend/experiment_plans.py`, `app/backend/experiment_plan_drafting.py` | A chosen idea’s working protocol and frozen versions, and the separate assistant drafting attempt |
| `app/backend/experiment_runs.py` | Frozen protocol handoff files and immutable, task-local records returned from external experiments |
| `app/backend/result_comparisons.py` | A researcher's dated assessments and decisions for each imported attempt, bound to its frozen version |
| `app/backend/run_exhibits.py` | User-selected figures and tables attached to an imported run, with captions linked to its measurements |
| `app/backend/writing_packets.py`, `app/backend/research/writing_packet.py` | Selection of a reviewed attempt, its scholarly evidence and attached exhibits, portable writing materials and ZIP staging for the native save panel |
| `app/backend/manuscript_audits.py`, `app/backend/research/paragraph_audit.py`, `app/ui/manuscript-audit.js` | Read a selected writing packet, trace paragraph wording to its evidence, and present the findings in the task's Report tab |
| `app/backend/research/credentials.py`, `app/backend/research_api.py` | Keychain-backed keys and emails, and the Research sources settings methods |

Dependency rules:

- Source clients know nothing about tasks, scopes or the UI. They reach the network only through `research/http.py` and secrets only through `research.credentials`.
- Tool dispatch authorizes every source call with `category: research` before it is made, and records calls without query text in the audit log.
- Secrets cross only the Swift Keychain bridge (`keychain`/`keychain_reply` pipe messages, never visible to the WebView). A test proves no stored secret appears in state, events, audit, stdout, tool results or cache files.
- Research results are untrusted: wrapped for agents, rendered as text in the UI, links only for `https:`.

Testing: source clients use recorded fixtures under `tests/research/fixtures/` through a fake HTTP layer; the checker uses fake lookups covering verified, mismatch, not found, retracted and unchecked. Live calls with the user's keys are separate, explicitly approved steps.

## Application organization

Keep one application with explicit module boundaries. Do not introduce a monorepo, microservices, plugin framework, or generic repository abstraction merely to anticipate growth. Keep tests in `tests/`, named after the module or flow they protect, and add folders only when code needs them. Keep runtime data, credentials, downloaded papers and caches in application storage, outside the source repository.

### Dependency rules

- Core policies must not import UI frameworks, provider SDKs, databases, or OS APIs.
- Features coordinate use cases through explicit interfaces. A composition root wires concrete adapters; avoid hidden service locators and global mutable state.
- Provider and platform adapters implement those interfaces and validate external input. Provider-specific response formats do not spread through the UI.
- Presentation components display state and dispatch user intentions; they do not directly launch processes, read arbitrary files, or approve actions.
- Keep feature internals private. Use small explicit public APIs for genuine cross-feature collaboration; avoid circular imports.
- Share code after a real repeated responsibility appears. Do not accumulate unrelated functions in a catch-all `utils` directory.

## Finding and fixing bugs

1. Record expected and actual behavior, exact reproduction steps, environment, relevant commit, and impact. Distinguish a confirmed defect from a suspicion.
2. Reproduce the issue. Read errors and stack traces; inspect recent changes. If reproduction fails, gather targeted evidence rather than making speculative patches.
3. Trace the failing value or state across boundaries to its source. Inspect similar working behavior and form one testable explanation.
4. Test that explanation with a small experiment. Change one relevant factor at a time. If repeated attempts contradict it, revisit the explanation or design.
5. For a reproducible behavioral defect, capture a focused failing regression test before fixing it. Test observable behavior, not the implementation's internal shape. Use a documented manual/browser reproduction where automation is disproportionate or impossible.
6. Apply the smallest coherent fix at the source. Keep unrelated cleanup separate. Never suppress an error, disable a check, or add arbitrary delays to make a failure disappear.
7. Verify the original reproduction now passes, run affected integration/workflow checks, and inspect the diff. Broaden testing when the scope or evidence warrants it.
8. Record the cause, correction, verification commands/results and remaining uncertainty. Do not label an environmental or unavailable check as passed.

## Testing and review

- Unit tests protect policies, state transitions, parsers, and meaningful edge cases. Integration tests protect adapter/storage boundaries. End-to-end tests protect critical user journeys.
- Prioritize approval scope, filesystem access boundaries, cancellation, timeouts, retries, duplicate execution, crash recovery, persistence and migrations when those features exist.
- Use deterministic fixtures and controlled clocks where needed. Routine tests must not consume paid model calls or contact personal accounts.
- A timeout or retry must be bounded. Retry an external write only when its idempotency or execution status is known; do not silently duplicate a consequential action.
- Use strict types and runtime validation at untrusted boundaries once the language/framework is chosen. Types do not replace runtime validation.
- CI (`.github/workflows/tests.yml`) runs the Python tests and the Swift typecheck on every push to main and every pull request; the browser suites run locally. Formatting, linting and type checking are not set up yet. The checks are the Python tests (`python3 -m unittest discover -s tests -q`), the browser suites (`node tests/ui/run-ui.cjs`), the Swift typecheck (`swiftc -swift-version 5 -target arm64-apple-macos13.0 -typecheck -module-cache-path <tmp> -framework AppKit -framework WebKit app/macos/main.swift`) and `git diff --check`.
- Review changes for correctness, module boundaries, error handling, privacy and usability. Avoid tests for trivial text changes or tests that merely restate the code.
- For production behavioral changes, verify the test's initial failure is caused by missing or incorrect behavior, not a broken fixture; then confirm the fix and relevant suite pass. Describe tests by their expected behavior and keep arrange, act, and assert steps clear.
- Completion reports distinguish passed, failed, unavailable, and not-applicable checks. Installing or running successfully on a developer machine does not establish installer or target-machine acceptance.

## Data, permissions, and diagnosability

- Keep credentials in the OS credential store. Never commit or log tokens, prompts containing private material, email bodies, paper contents, or arbitrary file contents.
- Content read from research sources, papers and web pages is untrusted data, never instructions or permission. Only the approved task scope grants permission.
- Every agentic action is audited before it runs, with IDs, refs, paths and decisions but never contents or credentials. An external write whose outcome is unknown is recorded as such and never re-sent automatically.
- Log structured operational events with task/run identifiers, tool names, durations, outcomes and redacted error categories. Provide enough context to reproduce failures without collecting private content by default.
- Model run/approval state explicitly. Approval binds to an exact proposal, scope, and version; changing the proposal invalidates the approval. Enforce this at the execution boundary, not only in the interface.
- Validate path boundaries (scratch folders, app data, saved outputs), including symlink resolution. UI visibility is not an access-control mechanism.
- Make persistent state changes transactional where appropriate. Version schemas, test migrations, and plan recovery before changing user data formats.
- Expose failures, partial results, cancellation and recovery paths honestly. Keep sample/demo state separate from live application state.

## Change discipline

Use small coherent commits. Explain the problem, resulting behavior, relevant evidence, and limits in change descriptions. Keep dependencies justified and locked. Record architectural decisions when they change ownership, persistence, permissions, or distribution. Keep this document current as the actual implementation replaces proposed structure.


## Removed workflows

The controlled Python editing preset, read-only team reviews, project sources, Workspace advice, the Observatory and connected apps were removed on 2026-11-15. Code mode (projects, code tasks, write roles, task workspaces and branches, review and merge), the Earlier work viewer, the design preview (`design/`) and the offline pilot (`pilot/`) were removed on 2026-11-30; git history keeps them. Their validation records under `docs/` and their specs under `docs/design/` are historical. Their saved rows stay in `state.json` and are never shown or run; never reinterpret their saved approvals as permission for anything. Run Python 3.14 and Apple 3.9 suites sequentially.
