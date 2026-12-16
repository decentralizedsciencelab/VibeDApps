# Contributing to VibeDApps

Thanks for your interest in contributing!

## Development setup

```bash
git clone https://github.com/viraaji/VibeDApps.git
cd VibeDApps
python -m venv .venv && source .venv/bin/activate
pip install -e ".[cli,dev,web]"
```

## Running the tests

The test suite is fully offline — no API keys, no network, no Node.js needed:

```bash
pytest
```

Lint before you push:

```bash
ruff check vibedapps tests
```

## Working on the web UI

The UI source lives in `web/` (Vite + React + Tailwind) and builds into
`vibedapps/web/static/`, which is git-ignored and served by `vibedapps serve`.

```bash
vibedapps serve                 # API on http://127.0.0.1:8000
cd web && npm install && npm run dev   # hot-reloading UI on :5173, /api proxied to :8000
```

Before testing the production path or cutting a release, build it:

```bash
make web                        # cd web && npm ci && npm run build
```

The API is covered by `tests/test_web_api.py` with a fake generator; the UI
has no unit tests — CI checks that it builds.

## Releasing

The `dev` extra installs the `build` package, so the setup above is all you
need. Build the UI first so the wheel carries it, then build the distributions:

```bash
make dist                       # make web && python -m build
```

## Making changes

- Keep Python 3.9 compatibility (no `X | Y` type unions, no `match` statements).
- The pipeline must keep working with zero external tools installed: every
  tool-based path needs an LLM-only fallback.
- New agents go in `vibedapps/agents/specialized/` and should subclass
  `BaseAgent` (generation agents) or `BaseReviewAgent` (review agents).
- New backend/frontend scaffolds go in `vibedapps/templates/`.
- Add a test for anything that can be tested without an LLM call.

## Pull requests

- One logical change per PR.
- Describe what the change does and why; link an issue if one exists.
- Make sure `pytest` and `ruff check` pass.

## Reporting issues

Open a GitHub issue with the command you ran, the spec file (if any), the
full error output, and your Python/Node versions.
