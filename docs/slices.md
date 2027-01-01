# Feature slices

Each slice is one whole feature a user can use when it lands: migration, service, API, MCP tools, UI and tests together. This order replaces the layer-by-layer order in section 8 of the implementation guide. Everything else in the guide stands.

Status values: `todo`, `spec` (waiting for approval), `ready` (spec approved), `building`, `review`, `uat`, `done`. Only the main session changes them.

| # | Slice | Needs | Status |
|---|---|---|---|
| S01 | Sign in and projects | none | done |
| S02 | Test cases and versions | S01 | done |
| S03 | Tags and search | S02 | done |
| S04 | Shared steps | S02 | done |
| S05 | Case reviews | S02 | done |
| S06 | Import and export | S03 | done |
| S07 | Suites and plans | S03 | ready |
| S08 | Cycles and execution runner | S04, S07 | ready |
| S09 | Evidence | S08 | ready |
| S10 | Automated reporting (SDK + pytest) | S06, S09 | ready |
| S11 | Traceability and RTM | S08 | ready |
| S12 | Dashboards | S08 | ready |

Slices whose needs are all `done` can run at the same time, each in its own worktree: S03, S04 and S05 first, then S06 and S07, then S09, S11 and S12.

## S01 Sign in and projects

Accepted: 2026-12-28

A user signs in, switches project, and an admin manages members and API tokens. This slice also carries the thinnest working version of every layer, so later slices only add to it.

- **Data:** `users`, `projects`, `project_members`, `project_api_tokens`, `audit_logs`.
- **API:** `/health`, `/auth/login`, `/auth/me`, `/users`, `/projects`, `/projects/{id}/members`, `/projects/{id}/tokens`.
- **MCP:** `/mcp` mounted over Streamable HTTP and authenticated with project tokens. No tools yet.
- **UI:** login, project switcher, members page, tokens page, app shell with a cold-start state.
- **Groundwork:** repo layout, settings, database engine, role checks, audit helper, error format, payload limit, response compression, CORS, test setup, CI, a command to create the first superadmin.
- **Accept when:**
  - Each role can do what it should and gets `403` for the rest.
  - A user who is not a member of a project cannot read anything in it.
  - A token is shown once, only its SHA-256 hash is stored, and a revoked token stops working on both the API and `/mcp`.
  - Only a superadmin can create users.
  - Each mutation writes an audit row with the right `actor_ref`.

## S02 Test cases and versions

Accepted: 2026-12-29

A QA engineer writes, edits, archives and looks back through test cases with ordered steps.

- **Data:** `test_cases`, `test_case_versions`.
- **API:** case create, read, list, update, archive, delete, version history.
- **MCP:** `get_test_case`, `create_test_case`, `update_test_case`, `archive_test_case`.
- **UI:** cases table, case editor with step editing, version history.
- **Accept when:**
  - `key_code` is unique inside a project, and the same key can exist in two projects.
  - Editing content creates a new version, and earlier versions never change.
  - Two people editing the same version do not silently overwrite each other.
  - Archived cases leave the default list and can be restored.
  - Deleting a case with history returns `409`. MCP has no delete tool.

## S03 Tags and search

Accepted: 2026-12-30

A user finds any case in seconds by words, a mistyped title, a key or tags.

- **Data:** `tags`, `test_case_tags`, the search columns on `test_cases`, `pg_trgm`, GIN indexes.
- **API:** tag catalog, bulk tag and untag, `/test-cases/search` with every filter in the guide and cursor paging.
- **MCP:** `search_test_cases`, resource `tms://{project_slug}/tags`.
- **UI:** `Cmd/Ctrl+K` search, tag and priority filters, tag manager, bulk tagging.
- **Accept when:**
  - Exact keys rank first, and a title with a typo is still found.
  - `tag_match=all` and `tag_match=any` give correct, different results.
  - Paging through results neither skips nor repeats a case.
  - With 2,000 seeded cases, the query plan uses the indexes.

## S04 Shared steps

Accepted: 2026-12-31

A user writes a step group once and reuses it in many cases.

- **Data:** `shared_steps`, referenced from `steps_json` by `shared_step_id`.
- **API:** shared step create, read, update, archive, where-used.
- **MCP:** `get_test_case` returns shared steps expanded.
- **UI:** shared step library, insert into the case editor, where-used list.
- **Accept when:**
  - Editing a shared step shows in every case that uses it.
  - Old case versions still show the step text as it was.
  - A shared step in use cannot be deleted (`409`).
  - A case cannot reference a shared step from another project.

## S05 Case reviews

Accepted: 2026-12-31

An author submits a case and a lead approves it or asks for changes.

- **Data:** `test_case_reviews` and the review columns on `test_cases`.
- **API:** `/submit-review`, `/reviews`, `/reviews/queue`.
- **MCP:** `list_pending_reviews`, `submit_case_review`.
- **UI:** review queue, review panel with comments and a diff from the last approved version.
- **Accept when:**
  - An approval is tied to one version, and a later edit makes the case unapproved again.
  - Only `qa_lead` and `admin` can approve.
  - The queue shows only cases waiting for review in the current project.

## S06 Import and export

Accepted: 2027-01-01

A team brings its Zephyr or Qase cases in from CSV or JSON, checking the outcome first.

- **Data:** `import_jobs`.
- **API:** `/test-cases/import/preview`, `/test-cases/import` with `Idempotency-Key`, export endpoints.
- **UI:** import wizard (upload, map columns, preview, apply), export button.
- **Accept when:**
  - Preview writes no cases and reports creates, updates and errors by row.
  - Applying gives the counts that preview promised.
  - Repeating a request with the same key does not import twice.
  - An oversized file returns `413`.
  - An export can be imported again with no changes reported.
  - Exported CSV cells cannot run as spreadsheet formulas.

## S07 Suites and plans

A lead groups cases by hand or by filter and gathers suites into a plan.

- **Data:** `test_suites`, `test_plans`.
- **API:** suite and plan create, read, update, archive, dynamic suite evaluation.
- **MCP:** resources `tms://{project_slug}/suites` and `tms://{project_slug}/active-plans`.
- **UI:** suite builder with live match count, plan builder.
- **Accept when:**
  - A dynamic suite uses the same filter logic as search and picks up newly matching cases.
  - A static suite keeps its order.
  - Archived cases do not appear in evaluated suites.

## S08 Cycles and execution runner

A tester runs a cycle and records results for whole cases or step by step.

- **Data:** `test_cycles`, `test_executions`, partial index on failed steps.
- **API:** create a cycle from suites, tags or a ticket, `PATCH /executions/{id}` with `mode="case"` and `mode="steps"`.
- **MCP:** `create_test_cycle`, `get_cycle_summary`, `record_test_execution`, `record_step_results`.
- **UI:** cycle builder, cycle progress, runner with keyboard shortcuts in both modes.
- **Accept when:**
  - An execution keeps the case version it was created with, even if the case is edited mid-cycle.
  - In steps mode, status and `failed_step_order` are derived when omitted.
  - A tester can finish a cycle using only the keyboard.
  - The UI, API and MCP record the same result in the same way.

## S09 Evidence

A tester attaches screenshots and logs to a result and opens them later.

- **Data:** evidence metadata only. File contents never go in Neon.
- **API:** presigned R2 upload and download endpoints.
- **UI:** attach, paste and preview in the runner and on past executions.
- **Infra:** 60-day lifecycle rule for `evidences/ephemeral/`, and `evidences/audit/` without expiry.
- **Accept when:**
  - Files go straight from the client to R2, not through the API.
  - Size and type limits are enforced before a URL is issued.
  - A member of another project cannot get a download URL.
  - Expired evidence shows as expired, not as an error.

## S10 Automated reporting (SDK + pytest)

An engineer marks a pytest test with a case key and CI results appear in the cycle.

- **API:** `/ingest` batch endpoint with `Idempotency-Key`, payload and compression telemetry.
- **SDK:** `TMSClient`, `tms.toml` loader, retries with jitter, `/health` wake-up, evidence upload helper, `report_case`, `report_steps`.
- **Plugin:** `pytest_tms` with the `tms` and `tms_mode` markers.
- **UI:** automated results in cycles, with source, build and retry count.
- **Infra:** GitLab CI and GitHub Actions templates, sample `tms.toml`.
- **Accept when:**
  - A sample pytest project reports passes and failures in both modes against a running API.
  - Settings resolve as defaults, then `tms.toml`, then `TMS_*`, then explicit override or marker.
  - Sending a batch twice records it once.
  - One bad item is reported without losing the rest of the batch.
  - If the TMS is down, the test run still ends with its own result.

## S11 Traceability and RTM

A lead sees which requirements are covered and whether they pass.

- **Data:** `requirements`, `traceability_links`.
- **API:** link and unlink, `/reports/rtm` with CSV and JSON export.
- **UI:** links on the case page, RTM matrix with coverage gaps.
- **Accept when:**
  - Each requirement shows its cases and the latest result of each.
  - Cases that have never been run show as not run, not as passing.
  - The export matches the screen under the same filters.

## S12 Dashboards

A lead sees project health at a glance.

- **API:** `/dashboards/overview`, `/dashboards/priorities`, `/dashboards/health`.
- **MCP:** `get_project_health`.
- **UI:** overview, priorities and flakiness views.
- **Accept when:**
  - Every number matches a direct count on a seeded dataset.
  - The rule for "flaky" is written down and shown in the UI.
  - An empty project shows an empty state, not zeros that look like failures.

## Open points in the guide

Settle each one in the slice named, before building the part it affects.

| Slice | Point | Answer (S01 settled 2026-12-28) |
|---|---|---|
| S01 | Migrations are listed under both `backend/` and `infra/`. | Alembic, in `backend/migrations/` only. |
| S01 | How users sign in is not specified. | Email and password, Argon2 hash, short-lived bearer token. |
| S01 | Allowing all of `*.pages.dev` lets any Cloudflare Pages site call the API. | Allow only this project's own Pages hostname and its previews. |
| S04 | "Edits show everywhere" conflicts with immutable versions. | Settled 2026-12-29: store the expanded step text in each case version. Editing a shared step makes a new version of every case that uses it. |
| S09 | `evidence_ttl_days` is configurable, but the R2 rule is a fixed 60 days for the prefix. | Settled 2026-12-31: keep 60 days fixed and drop the setting until someone needs it. |
| S10 | FastAPI's `GZipMiddleware` compresses responses only, so it will not unpack compressed SDK uploads. | Settled 2026-12-31: unpack gzip request bodies in our own code, with a limit on the unpacked size. |

## Pending fixes

Minor problems that acceptance tests found and that were left for later, with a criterion for each: `docs/specs/pending-fixes.md`.

## Before the first public deployment

Found while building S01. No slice covers these yet.

- Limit repeated failed sign-ins by account and by client address, and log them. A flood of sign-ins also slows the whole API. Avoid a hard account lockout, which would let anyone lock out a superadmin.
- Let users change their password, and let a superadmin reset one or deactivate a user.
- Run the GitLab CI pipeline once, or remove it. Only GitHub Actions has run so far.
- Set `PAGES_HOSTNAME`. Until then no Cloudflare Pages site can call the API.
