# BBM TMS

A test management system to replace Zephyr/Qase, on free-tier hosting.

- Architecture, stack and guardrails: @docs/claude_code_implementation_guide_for_tms.md
- Feature slices, their status and open points: `docs/slices.md`
- Slice specs: `docs/specs/`
- User acceptance tests and their results: `docs/uat/`

Where the two disagree on build order, `docs/slices.md` wins. The stack in the guide is locked: ask the user before replacing any part of it or adding a paid service.

## How work is done

Work is cut into whole features. A slice is finished when a user can use it in the UI, not when a layer is complete. Never build a layer ahead for later slices: no tables, endpoints or components the current slice does not use.

The user approves the work at three gates. Stop at each one and wait. Agents, tests and earlier approvals never count as the user's approval.

| Command | What it does | Stops at |
|---|---|---|
| `/spec <id>` | Writes the slice's spec in `docs/specs/` | Gate 1: the user approves the spec |
| `/build <id>` | Builds, reviews and verifies the slice, then runs UAT | Gate 2: the user tries the app |
| `/revise <id> <feedback>` | Applies feedback and tests again | Gate 2 again |
| `/approve <id>` | Records the user's acceptance, updates `README.md` and commits | Gate 3: the user confirms the commit |
| `/status` | Shows every slice and what is waiting | |
| `/run-app` | Starts the app | |
| `/seed-db` | Adds sample data to the local database | |
| `/clear-db` | Deletes all local data except the superadmin | Asks before deleting |

| Agent | Role |
|---|---|
| `slice-builder` | Builds the whole slice and fixes findings |
| `slice-reviewer` | Reviews the code, changes nothing |
| `slice-verifier` | Checks the acceptance criteria in the running app |
| `uat-tester` | Writes and runs the acceptance tests as a user |

A slice is not finished until `README.md` describes it. `/approve` updates it in the same commit, so the README never promises something that is not accepted yet.

One builder owns a slice from database to UI. Do not split a slice by layer between agents. Slices that run at the same time each get their own git worktree and branch.

## Code rules

- Business rules live in backend services. API routes and MCP tools are thin and call the same service.
- Every query on project data is filtered by `project_id`, and the role check happens on the server.
- Every mutation writes to `audit_logs` in the same transaction.
- Group code by feature inside `backend/`, `frontend/` and `sdk/`, so parallel slices rarely touch the same files.
- Tests run against real PostgreSQL, not SQLite: search, JSONB and generated columns depend on it.
- Secrets come from environment variables. Commit `.env.example`, never `.env`.

## Commands

Needs uv, Node 22 or newer and Docker. They work in Git Bash and in PowerShell. Each block starts at the repo root.

First time in a checkout:

```sh
uv run --no-project scripts/init_env.py   # writes .env with generated secrets
docker compose up -d --wait               # PostgreSQL 17 in bbm-tms-db, port 55432
cd backend
uv sync
uv run alembic upgrade head
uv run python -m tms create-superadmin    # uses SUPERADMIN_* from .env
cd ../frontend
npm ci
```

Run it, in two terminals. Sign in at http://localhost:5173 with SUPERADMIN_EMAIL and SUPERADMIN_PASSWORD from `.env`:

```sh
cd backend
uv run python -m tms serve --reload       # API and /mcp on port 8000
```

```sh
cd frontend
npm run dev                               # UI on port 5173
```

Fill or empty the local database. Both refuse a database that is not on this machine:

```sh
cd backend
uv run python -m tms seed                 # adds missing sample data, safe to repeat
uv run python -m tms clear                # deletes everything but the superadmin, asks for the name first
```

Check it. `.github/workflows/ci.yml` and `.gitlab-ci.yml` run the same commands, so change them together:

```sh
cd backend
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest                             # side by side, on its own <database>_test_gw0 and so on
cd ../frontend
npm run lint
npm run typecheck
npm test
npm run build
```

In a worktree, share the one database container but not the database or the ports. Replace the first two commands with the ones below, then go on from `cd backend`:

```sh
uv run --no-project scripts/init_env.py --from <main checkout>/.env --name s03 --offset 3
uv run --directory backend python -m tms create-db
```

## Adding a feature

- **Backend:** a package in `backend/tms/features/` with `models.py`, `routes.py` (`router`) and `mcp.py` (`register`). They are found by name, with nothing to register.
- **Service calls:** start with `open_project(session, principal, project_id, needed_role)` from `tms/access.py`, or with `lock_project` (see Locks), and call `audit.record` for each change. Services flush and never commit: the API route or `mcp_call` owns the transaction. Give an `AppError` a `field`, and the form shows its message under that field.
- **Editing:** when two people can edit the same thing, lock its row, compare `revision` and raise `StaleRevision`, as `update_case` does. Show who made a change with `actor_names` from `tms/actors.py`.
- **Locks:** the project first, with `lock_project` in `tms/access.py`, which checks the role again after waiting and whose text gives the whole order. Then shared steps by id, then test cases by id. After waiting for any other lock, call `check_again`. Never ask for the project while holding a case. Whatever changes tags, or which cases have them, takes the project lock.
- **Search:** what changes the title, preconditions or steps of a case also writes `search_columns`. Whatever changes the tags of a case raises its `revision`, without a new version.
- **Many cases:** change them with `update_many` and `create_many` in `cases/service.py`, whose number of statements does not grow with the cases. Whatever takes the filters of the list, such as the export, finds its cases with `find_cases` in `cases/search.py`.
- **Import:** the preview and the import share `make_plan`, and the import refuses a preview that is out of date. A new field of a case also goes into the layouts and the export in `case_transfer/`.
- **Shared steps:** `steps_json` can hold entries with a `shared_step_id` that carry their own copy of the text. Read steps through `all_steps` in `cases/service.py`, which gives the plain ones in order. A case gets versions in `update_case`, `create_case` and, for many cases at once, `_new_versions` behind `add_versions`, `update_many` and `create_many`: a new column of a version goes into all of them.
- **Reviews:** an approval belongs to one version, and the database refuses an approved case whose `current_version` moved on. Whatever makes a version goes through `update_case` or `_new_versions`, which reset it. Review actions never raise `revision`. Reviews are never deleted, so a case with any cannot be deleted either.
- **Reads:** what has to fit together in one answer is read with one statement, because another request can save or delete between two. `after_statement` in `backend/tests/conftest.py` tests that.
- **MCP tools:** arguments a tool does not have are refused for every tool in `tms/mcp_server.py`. Put `extra="forbid"` on models nested in arguments, which it does not check.
- **Migration:** one file, revision id `s02` and so on. When two slices land in parallel, the second one points its `down_revision` at the first before it merges.
- **Frontend:** a folder in `frontend/src/features/` whose `feature.tsx` exports routes and menu items. Start project query keys with `projectKey(project, ...)`. Use `<Form>` instead of `<form>`, and return `mutateAsync(...)` from its `onSubmit`, so a double click sends one request. Put `required`, `type` and `pattern` on `TextField`, `TextAreaField` and `SelectField`: `<Form>` checks them and shows the message under the field. Give a `pattern` its own message with `data-format`, and limit long text with `data-limit`, because `maxLength` cuts off pasted text without a word. A project opens on `cases`. `projectBar` puts something in the top bar of every project page. A menu item can show a count with `Badge`. Buttons that add, move or remove items in a list use `useOneClick`. After a change, call `useUpdateList` from `onSuccess` and never await a reload. Never ask on a timer, because a tab left open would keep the free hosting awake: ask on another page and on return to the tab, as `askQueue` does. For a phone, a wide table is `stacked`, as in `QueuePage.tsx`.
- **Long forms:** ask before leaving with `<ConfirmLeave>`, and keep the text over an expired session with `useKeepDraft` from `src/lib/draft.ts`.
- **Project routes with a body:** add a valid body to `BODIES` in `backend/tests/test_platform.py`. The test there calls every `{project_id}` route as an outsider.
- **Roles:** when a feature gives a role new rights, update `ROLE_ABILITIES` in `frontend/src/lib/roles.ts`. It explains the roles wherever one is chosen, for members and tokens alike.
- **Sample data:** add some for the feature to `seed` in `backend/tms/sample_data.py`, through the services. `clear` covers new tables by itself.
- **Request bodies** are limited to `MAX_BODY_BYTES` for every route except POST on the two import routes, which take twice `MAX_IMPORT_BYTES`, because JSON escapes the text of the file. The file itself is limited to `MAX_IMPORT_BYTES`. `LargeBodies` in `core/body_limit.py` checks the caller before it reads a large body and gives the app one at a time.
