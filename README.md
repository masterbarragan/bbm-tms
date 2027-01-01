# BBM TMS

[![CI](https://github.com/masterbarragan/bbm-tms/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/masterbarragan/bbm-tms/actions/workflows/ci.yml)

A test management system for manual and automated testing, meant to replace Zephyr or Qase and to run on free hosting plans.

> **Early development.** You can write, import, tag, find and review test cases, but not run them yet. It is not ready for a public deployment.

## What works today

- **Accounts:** email and password sign-in. A superadmin creates the users.
- **Projects:** each project's data is only visible to its members.
- **Test cases:** write cases with ordered steps, preconditions, a priority, a kind and a status. Keys are automatic (`TC-1`) or your own, such as the ones you have in Zephyr. Cases can be archived and restored, and one still at version 1 that was never in a review can be deleted by a QA lead or admin.
- **Shared steps:** write a group of steps once, such as signing in, and use it in many test cases. Editing its steps gives every test case that uses it a new version. You can also turn it into normal steps in a single test case.
- **Versions:** changing the title, preconditions or steps makes a new version. Earlier versions stay readable and never change.
- **Reviews:** submit a test case for review, and it waits in a queue. A QA lead or admin compares it with the last approved version, then approves it or asks for changes. An approval belongs to one version, so a later change to the content ends it. Comments and decisions stay in the history for good. You can also compare any two versions of a test case.
- **Search:** find a case by its key, by words from its title, preconditions or steps, or by a mistyped title. Accents do not matter. Filter by tags, priority, kind and status, sort the list, and share it as a link.
- **Quick search:** `Ctrl+K` (`Cmd+K` on a Mac) finds and opens a case from any page of a project.
- **Tags:** tag one case, or up to 500 at once. A QA lead or admin renames and deletes tags for the whole project.
- **Import:** a QA lead or admin brings in test cases from a CSV file, such as an export from Qase or a spreadsheet, or from a file exported here. You choose which column is which, and a preview shows what will be new, changed or wrong before anything changes. A Qase export is recognised, and its suites become tags. A file can have up to 5 MB, 5,000 test cases and 50,000 steps. An import cannot be undone.
- **Export:** everyone in a project can save the list, with its filters, as CSV or JSON, and it can be imported again. For CSV you choose commas or semicolons, whichever your spreadsheet program uses. Some texts in a CSV file get an extra `'`, so that a spreadsheet does not run them as formulas. The import removes it.
- **Safe editing:** if two people edit the same case, nobody's work is overwritten without a warning. Unsaved text comes back when a session expires.
- **Roles:** viewer, QA engineer, QA lead and admin, set per project.
- **API tokens:** for pipelines and AI agents. Each one works in a single project, is shown once and can be revoked.
- **Audit log:** every change is recorded with who made it.
- **MCP server:** AI agents connect with a project token to search, read, create, update, tag and archive test cases, and to list the tags. They can also read the review queue, comment and ask for changes. They cannot delete or approve.

Planned: suites and plans, test runs, evidence, a Python SDK with a pytest plugin, traceability and dashboards. See the [slice plan](docs/slices.md) for the order and status.

## Run it on your computer

You need [uv](https://docs.astral.sh/uv/), [Node.js](https://nodejs.org/) 22 or newer and [Docker](https://www.docker.com/). The commands work in PowerShell and in Git Bash.

**1. Set it up once.** Start in the project folder:

```sh
uv run --no-project scripts/init_env.py
docker compose up -d --wait
cd backend
uv sync
uv run alembic upgrade head
uv run python -m tms create-superadmin
cd ../frontend
npm ci
```

The first command writes a `.env` file with generated passwords. Git ignores that file; never commit it.

**2. Start the API,** from the project folder:

```sh
cd backend
uv run python -m tms serve --reload
```

**3. Start the app** in a second terminal, also from the project folder:

```sh
cd frontend
npm run dev
```

**4. Sign in** at http://localhost:5173 with `SUPERADMIN_EMAIL` and `SUPERADMIN_PASSWORD` from `.env`.

After a restart of your computer, run `docker compose up -d --wait` before steps 2 and 3. After getting a newer version of the project, run `uv sync` and `uv run alembic upgrade head` in `backend`, and `npm ci` in `frontend`.

| Address | What it is |
|---|---|
| http://localhost:5173 | The app |
| http://localhost:8000/api/v1/docs | API reference, where you can try each call |
| http://localhost:8000/health | Health check |
| http://localhost:8000/mcp | MCP server (Streamable HTTP). Send a project token as `Authorization: Bearer <token>` |

### Sample data

Run these in `backend`. They refuse to touch a database on another machine.

```sh
uv run python -m tms seed     # adds sample users, projects, tokens, test cases, shared steps, tags and reviews
uv run python -m tms clear    # deletes everything except the superadmin
```

`clear` cannot be undone. It asks you to type the name of the database first.

## Run the checks

The database must be running. The tests use their own databases, not the one with your data.

```sh
cd backend
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
```

```sh
cd frontend
npm run lint
npm run typecheck
npm test
npm run build
```

GitHub Actions runs the same checks on every pull request and every push to `main`.

## How it is built

| Part | Technology | Planned hosting |
|---|---|---|
| App | React, Vite, TanStack Query, TypeScript | Cloudflare Pages |
| API and MCP server | Python, FastAPI, SQLAlchemy, Alembic | Render |
| Database | PostgreSQL 17 | Neon |
| Evidence files (planned) | S3-compatible storage | Cloudflare R2 |

```text
backend/    API, MCP server, database migrations and tests
frontend/   Web app and its tests
scripts/    Writes the local .env
docs/       Slice plan, specs and acceptance tests
.claude/    Claude Code agents and commands for this project
```

## Documentation

- [Slice plan](docs/slices.md): features, their order and status, and what is missing before a public deployment
- [Implementation guide](docs/claude_code_implementation_guide_for_tms.md): architecture and guardrails
- [CLAUDE.md](CLAUDE.md): how work is done here, code rules and how to add a feature
- [Acceptance tests](docs/uat/): test cases and the results of each run
