# CLAUDE.md — Test Management System (TMS) Implementation Brief

## 1. Objective & Context
Build a cost-effective ($0/month free-tier) Test Management System (TMS) to replace Zephyr/Qase for **300–2,000+ test cases**, supporting:
- Manual and automated testing (Pytest / Playwright / Evals / WCAG).
- Multi-project isolation and basic user/role management.
- Dynamic tagging, hybrid full-text + fuzzy search, dashboards, RTM (Requirements Traceability Matrix), Test Case Review workflows, Shared Steps, CSV/JSON import with dry-run, and step-level execution reporting.
- Native **MCP server** (Streamable HTTP) for AI agents.
- **Python SDK (`tms_sdk`)** with `tms.toml` configuration (`case` vs `steps` reporting modes), compression, batching, idempotency, and backpressure.

## 2. Locked Stack ($0 Target)
- **Frontend / UI:** Cloudflare Pages (React + Vite SPA, zero sleep, dynamic API-driven UX).
- **Backend / API + MCP:** Render (FastAPI + Python, native or Docker, handles cold starts gracefully).
- **Database:** Neon (PostgreSQL, `pool_pre_ping=True`, `pg_trgm` + FTS, `JSONB` with GIN).
- **Evidence Storage:** Cloudflare R2 (S3-compatible via `boto3`, prefix `evidences/ephemeral/` with **60-day lifecycle expiration**, audit prefix `evidences/audit/`).
- **CI/CD Origin:** GitLab CI / GitHub Actions.

## 3. Core Architecture & Guardrails
### Compression & Downstream Flow Control (Critical)
- Enable `GZipMiddleware` in FastAPI and enforce strict payload size limits (`413` on oversized uploads).
- Use **presigned URLs** for direct R2 uploads when possible so large artifacts never double-buffer in Render RAM.
- Compress logs/reports (`gzip`/`zstd`), prefer WebP/compressed screenshots, and attach artifacts on `failed` by default.
- Enforce bounded batching (`batch_size`), concurrency semaphores, `Idempotency-Key`, and exponential backoff + jitter (including `GET /health` wake-up for Render cold starts).
- Track payload/compression telemetry in `import_jobs` / `test_executions` without storing raw blobs in Neon.

### Security & Governance
- Isolate all entities by `project_id`; enforce `UNIQUE (project_id, key_code)`.
- Roles per project: `viewer`, `qa_engineer`, `qa_lead`, `admin` (plus `is_superadmin` for user creation).
- Project-scoped CI/MCP API tokens (store SHA-256 hash only).
- **No hard-delete via MCP.** Prefer archiving (`is_archived=true`) and return `409 Conflict` on destructive deletes with active history unless explicitly authorized.
- Log mutations to `audit_logs` with `actor_ref` (`user:<id>`, `ci:<token>`, `agent:<name>`).

## 4. Database Schema Requirements (Neon PostgreSQL)
Implement SQL migrations (Alembic or versioned `.sql` scripts) covering:
1. **Users & Multi-Project:** `users`, `projects`, `project_members` (`admin`, `qa_lead`, `qa_engineer`, `viewer`), `project_api_tokens`.
2. **Test Cases & Versioning:** `test_cases` (with `UNIQUE (project_id, key_code)`, `priority`, `kind`, `status`, `review_status`, `reviewed_version`, `approved_by_user_id`, `approved_at`, `metadata_json`, `search_body`, generated `search_vector` `tsvector` with `'simple'` dict), `test_case_versions` (immutable `v1`, `v2`..., optional `parameters_json`), `test_case_reviews`.
3. **Shared Steps:** `shared_steps` referenced from `steps_json` via `shared_step_id`.
4. **Tags & Search:** `tags` (`UNIQUE (project_id, name)`), `test_case_tags`, `pg_trgm` extension, GIN indexes on `search_vector`, `title`, `key_code`.
5. **Planning & Execution:** `test_suites` (static + dynamic `filter_json`), `test_plans`, `test_cycles` (`target_ticket_key`, `build_ref`, `environment`), `test_executions` (`step_results_json`, `failed_step_order`, `retry_count`, `error_signature`, partial index on failed steps).
6. **Traceability, Imports & Audit:** `traceability_links`, `import_jobs` (`UNIQUE (project_id, idempotency_key)`, dry-run & counts), `audit_logs`.

## 5. Backend API & MCP (`/api/v1` + `/mcp`)
- **Auth & Projects:** `/auth/login`, `/auth/me`, `/users`, `/projects`, `/projects/{id}/members`, `/projects/{id}/tokens`.
- **Cases & Reviews:** CRUD, archive, version bump, `/submit-review`, `/reviews`, `/reviews/queue`, hybrid `/test-cases/search` (`q`, `tags`, `tag_match=all|any`, `priority`, `kind`, `cursor`).
- **Import/Export:** `POST /test-cases/import/preview` (dry-run), `POST /test-cases/import` (CSV/JSON + `Idempotency-Key`), export endpoints.
- **Tags & Suites:** Catalog CRUD, bulk tag/untag, dynamic suite evaluation.
- **Cycles & Executions:** Create cycle from suites/tags/ticket, `PATCH /executions/{id}` supporting **both** `mode="case"` and `mode="steps"` (auto-deriving status & `failed_step_order` when omitted), `/ingest` batch endpoint, R2 presigned URL endpoint.
- **Dashboards & RTM:** `/dashboards/overview`, `/dashboards/priorities`, `/dashboards/health`, `/reports/rtm` (with `latest_exec` CTE + CSV/JSON export).
- **MCP Server (`/mcp`):** Streamable HTTP reusing service layer & auth:
  - Tools: `search_test_cases`, `get_test_case`, `get_cycle_summary`, `get_project_health`, `create_test_case`, `update_test_case`, `create_test_cycle`, `record_test_execution`, `record_step_results`, `archive_test_case`, `list_pending_reviews`, `submit_case_review`.
  - Resources: `tms://{project_slug}/tags`, `tms://{project_slug}/suites`, `tms://{project_slug}/active-plans`.

## 6. Python SDK (`tms_sdk`) & Config (`tms.toml`)
- Support config precedence: **defaults < `tms.toml` < env vars (`TMS_*`) < explicit override / Pytest markers**.
- `tms.toml` sections: `[project]`, `[reporting]` (`mode = "case" | "steps"`, `derive_status_from_steps`, `attach_evidence_on`, `evidence_ttl_days`), `[evidences]` (`compress_logs`, `max_upload_mb`, `ttl_days`), `[ingest]` (`batch_size`, `max_concurrency`, `timeout_sec`), `[retry]` (`wake_health_check`, `max_attempts`).
- `TMSClient` with `httpx`, retries + jitter, `Idempotency-Key`, R2 presigned upload helper, and `executions.report_case(...)` + `executions.report_steps(...)`.
- Pytest plugin (`pytest_tms`) mapping `@pytest.mark.tms("KEY-1")` and optional `@pytest.mark.tms_mode("steps"|"case")`, uploading failure artifacts to `evidences/ephemeral/{project_slug}/...`.

## 7. Frontend UI (Cloudflare Pages — React + Vite)
- Configure CORS on FastAPI for `*.pages.dev` and `localhost:5173`; handle Render cold-start states cleanly.
- Views: Project/Auth switcher, Test Cases table + `Cmd/Ctrl+K` search + tag/priority filters + Review queue, Import wizard (dry-run preview), Suites/Plans/Cycles builder, Execution Runner (keyboard shortcuts + step-level & case-level reporting), Dashboards (overview, priorities, flakiness), and RTM matrix.

## 8. Suggested Repo Structure & Execution Order
```text
repo/
├── backend/          # FastAPI, SQLAlchemy, Alembic/SQL, R2 service, /mcp
├── sdk/tms_sdk/      # Python SDK + pytest_tms plugin + tms.toml loader
├── frontend/         # React + Vite + TanStack Query + Charts (Cloudflare Pages)
└── infra/            # SQL migrations, R2 lifecycle docs, CI templates
```
Execute in order:
1. Create `infra/` SQL schema + `backend/` config, Neon engine (`pool_pre_ping=True`), R2 client, `/health`, auth & RBAC.
2. Implement Test Cases, versioning, tags, hybrid search, shared steps, reviews, and CSV/JSON import (preview + apply).
3. Implement Cycles, `case`/`steps` executions, batch `/ingest`, presigned R2 uploads, dashboards, and RTM.
4. Mount `/mcp` Streamable HTTP server reusing services.
5. Build `sdk/tms_sdk` + `pytest_tms` + sample `tms.toml`.
6. Build `frontend/` React + Vite SPA wired to `/api/v1`.