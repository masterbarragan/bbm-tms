# S10 Automated reporting (SDK and pytest)

Status: waiting for approval (Gate 1). Written on 2026-12-29, before S08 and S09 were built. `/build` checks it against the finished slices first.

## Who it is for

- **Automation engineers** mark a pytest test with a case key. When it runs in CI, the result appears in a cycle.
- **QA leads and testers** see automated and manual results side by side, with the error and the build.
- **Anyone who writes Python** can report from other tools with the SDK.

## Acceptance criteria

The examples use "Web shop" and its CI token `gitlab-ci` with the QA engineer role.

### Reporting from pytest

- **AC1 Whole case.** A test marked `@pytest.mark.tms("TC-1")` passes and one marked `TC-2` fails. After the run, the cycle shows `TC-1` passed and `TC-2` failed with the error text, both by "gitlab-ci (CI)", with the build and environment.
- **AC2 Steps.** A test with `@pytest.mark.tms_mode("steps")` reports 3 steps and fails in the second. The case shows step 1 passed, step 2 failed, step 3 not run, and "Failed at step 2".
- **AC3 One cycle for a pipeline.** Four parallel jobs of one pipeline, and `pytest-xdist` workers, report into the same cycle. It is created once, even if they start at the same moment.
- **AC4 Several tests for one case.** A test with 3 parameters, of which one fails, makes the case failed, and the page lists all three.
- **AC5 Retries.** A test that fails and passes when repeated, inside the run or in a second job of the same pipeline, is passed with "1 retry".
- **AC6 Failure files.** A failed test uploads its captured output, compressed, and the files it attached. Passed tests upload nothing by default.
- **AC7 The tests decide.** With the TMS switched off, the run ends with the same exit code as without the plugin, at most 2 minutes later, with one clear warning. This also holds for a wrong token, an unknown key, or an error in the plugin itself.
- **AC8 Off on a laptop.** Without `TMS_TOKEN` nothing is sent, and one line says that reporting is off. Unmarked tests are never reported.

### Settings

- **AC9 Order.** With `mode = "case"` in `tms.toml`, `TMS_REPORTING_MODE=steps` in the environment, and the marker `tms_mode("case")` on one test, that test uses `case` and all others use `steps`. A test covers all four levels for every setting.
- **AC10 Mistakes in settings.** An unknown setting is named in a warning. A token in `tms.toml` is refused with an explanation, because that file is committed.

### Sending

- **AC11 Twice is once.** The same batch with the same `Idempotency-Key`, one after the other or at the same time, is recorded once, and both get the same answer.
- **AC12 One bad item.** In a batch of 50 with one unknown key, 49 are recorded, and the answer names the bad item with its position and reason.
- **AC13 Sleeping server.** If the server needs 60 seconds to wake, the results still arrive. Retries wait longer each time with some randomness, and never more than `max_concurrency` requests run at once.
- **AC14 Compressed.** The SDK sends compressed batches. A body that is small when compressed but unpacks to more than 8 MB gives `413`, without the server unpacking all of it.
- **AC15 People win.** An automated result does not replace one that a person recorded in the same cycle. The answer reports it as `kept_manual`.

### Access and records

- **AC16 Roles, isolation, audit.** A viewer token gets `403`. A token can only report to its own project. Each changed result writes an audit row with `ci:gitlab-ci`.
- **AC17 Telemetry.** Each batch stores its received and unpacked size and its counts, but not its content.
- **AC18 Try it.** A new user follows the SDK's README with the sample project and sees results in a local TMS within 10 minutes.

"Accept when" in `docs/slices.md` is covered by AC1 and AC2 (both modes), AC9 (settings), AC11 (twice), AC12 (bad item) and AC7 (TMS down).

## Rules

- **Which cycle:** by `cycle_id` if set. Otherwise by `run_key`, a text that names the pipeline, such as `gitlab:12345` or `github:98765`, which the SDK reads from CI. The first batch creates the cycle, and the others find it. Without either, the SDK makes a new `run_key` for each run.
- **Which cases:** a case that is not in the cycle yet is added with its current version.
- **From tests to a case:** the server keeps the latest result of each test. The case gets the worst of them: failed, then blocked, passed, skipped. In steps mode, the steps come from the test that decided the status. "Latest" goes by the time the run started, so batches may arrive in any order.
- **From pytest to a status:** passed is `passed`. A failed test, or an error after it, is `failed`. An error before the test starts is `blocked`, because the product was not tested. Skipped and expected failures are `skipped`. An unexpected pass is `passed`, or `failed` when marked strict.
- **Closed cycles** refuse the whole batch (`409`).

## Data model

Migration `s10`.

- **`test_cycles`** gains `run_key`, unique in the project when set, and `source` (`manual`, `automated`).
- **`test_executions`** gains `retry_count`, `duration_ms`, and `tests_json`: up to 200 tests, each with id, status, duration, retries, start time and up to 4,000 characters of error text.
- **`import_jobs`** (S06) gains `kind` (`cases`, `results`), `unpacked_bytes` and `cycle_id`. Its unique key gives AC11.

`error_signature` from the guide is left out, see the questions.

## API

`POST /api/v1/projects/{project_id}/ingest`, lowest role qa_engineer, with `Idempotency-Key` and optionally `Content-Encoding: gzip`.

```json
{
  "cycle": {
    "run_key": "gitlab:12345", "name": "Nightly 12345",
    "build_ref": "a1b2c3d", "environment": "staging"
  },
  "run_started_at": "2026-12-29T02:00:00Z",
  "results": [
    {
      "key": "TC-2", "test_id": "tests/test_cart.py::test_pay[visa]",
      "mode": "steps", "duration_ms": 5120, "retries": 0,
      "step_results": [{"order": 1, "status": "passed"}, {"order": 2, "status": "failed"}],
      "error": "AssertionError: total is 0.00"
    }
  ]
}
```

It answers `200` with `{cycle_id, recorded, unchanged, items}`. Each item has `index`, `key`, `outcome` (`recorded`, `unchanged`, `kept_manual`, `error`), `execution_id`, and for errors `code` and `message`. The SDK uses `execution_id` for the uploads of S09.

| Status | Code | When |
|---|---|---|
| `409` | `conflict` | The cycle is closed or archived |
| `409` | `idempotency_key_reused` | The same key with other content |
| `413` | `payload_too_large` | Over 1 MB as sent, or over 8 MB unpacked |
| `415` | `unsupported_encoding` | Another encoding than gzip, or gzip on another route |
| `422` | `validation_error` | The batch itself is malformed, or has more than 500 results |

There are no new MCP tools. Agents use the recording tools from S08.

## SDK

Folder `sdk/`, package `tms-sdk` with `tms_sdk` and the plugin `pytest_tms`. Needs Python 3.11 or newer and depends only on `httpx`. pytest is optional.

```toml
[project]
url = "https://tms.example.com"
id = 1

[reporting]
mode = "case"
derive_status_from_steps = true
attach_evidence_on = "failed"   # failed, always, never

[evidences]
compress_logs = true
max_upload_mb = 10

[ingest]
batch_size = 100
max_concurrency = 2
timeout_sec = 30

[retry]
wake_health_check = true
max_attempts = 5
```

- Environment names follow the sections: `TMS_REPORTING_MODE`, `TMS_INGEST_BATCH_SIZE` and so on. `TMS_URL`, `TMS_PROJECT_ID` and `TMS_TOKEN` are short, as are `TMS_BUILD_REF`, `TMS_ENVIRONMENT`, `TMS_RUN_KEY` and `TMS_CYCLE_ID`.
- `TMSClient` has `executions.report_case(...)`, `executions.report_steps(...)` and `evidence.upload(...)`.
- In a test, the fixture `tms_step` marks steps, `with tms_step(1): ...`, and `tms_attach(path)` adds a file.
- The token is never printed, also not in errors or debug logs.

## Screens

| Screen | What changes |
|---|---|
| Cycles | "Automated" or "Manual", with a filter |
| Cycle | Duration and retries, and a filter for results with retries |
| Runner page of an automated result | The tests behind the result with status, duration, retries and error text. A person can still replace the result. |

| Part | Empty | Loading | Error |
|---|---|---|---|
| Cycles filtered by "Automated" | "No automated results yet", with a link to the SDK's README | As in S08 | As in S08 |
| Tests of a result | "The report has no error text" | As in S08 | As in S08 |

An open cycle page loads new results every 15 seconds while it is visible, so that a running pipeline can be followed.

## Infrastructure

- `infra/ci/gitlab-ci.yml` and `infra/ci/github-actions.yml`: templates to copy into a test project.
- `sdk/examples/`: a small pytest project with both modes, a failure file and a sample `tms.toml`.
- `.github/workflows/ci.yml` and `.gitlab-ci.yml` also check the SDK, on Python 3.11 and the newest version.

## Also changes

- `ROLE_ABILITIES`, `CLAUDE.md` with the SDK commands, and sample data: one automated cycle with a retry.

## Out of scope

- Publishing the SDK on PyPI, and SDKs in other languages.
- Plugins for Playwright Test in JavaScript, Robot Framework or JUnit XML files.
- Creating cases from tests that have no key.
- Keeping unsent results on disk to send later.
- Special views for evals or WCAG results. They are reported as normal cases.

## Open questions

1. **How is the SDK installed?** Suggested: from this Git repository. PyPI can follow when others use it.
2. **What does an error in a fixture mean?** Suggested: `blocked`, because the product was not tested. Some teams prefer `failed`.
3. **Should automated results replace a person's result?** Suggested: no.
4. **Should `error_signature` wait?** The guide lists it, but no screen uses it. Suggested: leave it out until failures are grouped by error somewhere.
5. **Is gzip enough?** The guide also mentions zstd. Suggested: gzip only, as every tool can produce it.
6. **`evidence_ttl_days` and `ttl_days` in `tms.toml`?** Suggested: dropped, following the answer to question 1 in S09.
7. **May S10 wait for S06?** `docs/slices.md` says S10 needs only S09, but it stores its batches in `import_jobs`, which S06 creates. Suggested: yes, and add S06 to what S10 needs.
