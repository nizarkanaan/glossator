# Contributing to Glossator

Thanks for your interest. Open an issue to discuss an idea before sending a pull request, so we can agree on the approach first.

## Build and run

You need an Apple Silicon Mac with macOS 13 or later, the Xcode command-line tools and Python 3.9 or later. The app has no third-party Python or JavaScript dependencies.

```sh
python3 scripts/build-macos-app.py
open dist/Glossator.app
```

For isolated development state, start the app binary with `--data-root /absolute/test/directory`.

## Repository layout

| Path | What it holds |
| --- | --- |
| `app/macos/` | The native shell (`main.swift`) and the app icon |
| `app/backend/` | The Python backend: state, request router, scheduler, scope, audit, agent runtimes and research sources |
| `app/ui/` | The web UI the shell loads: plain HTML, CSS and JavaScript, with no build step |
| `tests/` | Python unit and end-to-end tests |
| `tests/ui/` | Browser suites and their runner |
| `scripts/` | The app build and the app icon |
| `docs/` | Conventions, dated design records and history; see [docs/README.md](docs/README.md) |

## Tests

Run these before you open a pull request:

```sh
python3 -m unittest discover -s tests -q
node tests/ui/run-ui.cjs
```

- The browser suites need Node.js and Playwright with Chromium. Run one suite with `node tests/ui/run-ui.cjs <suite>`, for example `research-cards-ui`. A suite passes when it prints its `{"suite":…}` line.
- Routine tests use fake CLIs, a fake runtime and recorded source replies. They never call a real model or touch your accounts.
- Check that the Swift shell still compiles: `swiftc -swift-version 5 -target arm64-apple-macos13.0 -typecheck -module-cache-path <tmp> -framework AppKit -framework WebKit app/macos/main.swift`.

## Conventions

- Read [docs/engineering.md](docs/engineering.md) and [AGENTS.md](AGENTS.md) first. AGENTS.md also guides coding agents working in this repository.
- Agents in Glossator stay read-only: no commands and no file changes. Every team and scope is approved by the user.
- Use only the CSS variables in `app/ui/desk.css`, keep light and dark appearance, and keep layouts working down to 320px wide.
- For a behaviour fix, write a test that fails first, then make it pass.
- Write a new feature's design to `docs/design/specs/` and its plan to `docs/design/plans/`.
- Commit messages are one plain sentence that says what changed.
