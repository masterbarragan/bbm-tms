# S08 Cycles and execution runner

Status: approved by the user on 2026-12-31, with every suggested answer under "Open questions". Written on 2026-12-29. Checked on 2026-12-31 against the finished S01 to S05. `/build` checks it again against the slices it needs.

## Who it is for

- **QA engineers** start a test cycle for a build and record results, for a whole case or step by step.
- **QA leads and admins** also reopen a cycle and archive one made by mistake.
- **Viewers** follow the progress.
- **AI agents** create cycles, record results and read a summary.

## Acceptance criteria

The examples use "Web shop" with Leo (QA lead), Mia (QA engineer) and Sam (viewer).

### Creating a cycle

- **AC1 Build it.** Mia creates "Release 2.4, round 1" from the plan "Release 2.4" with the build `2.4.0-rc1`, the environment `staging` and the ticket `SHOP-812`. Before saving she sees "34 cases, 2 drafts left out". Afterwards the cycle has 34 cases, all "Not run".
- **AC2 Sources.** A cycle can be made from a plan, suites, tags, hand-picked cases, or several of these together. A case that several sources find appears once. Archived cases are never included. Drafts are included only when "Include drafts" is ticked. "Manual cases only" leaves out automated ones, and the preview says how many.
- **AC3 The version stays.** `TC-1` is at version 2 when the cycle is created. Mia edits it to version 3. The cycle still shows and records version 2, with the notice "This case has changed since. Version 3 is current." A cycle created now uses version 3. Later changes to a suite or plan do not change the cycle.

### Recording

- **AC4 Whole case.** Mia marks `TC-1` as passed, failed, blocked or skipped, with an optional comment. The result shows her name and the time, and the progress changes at once.
- **AC5 Step by step.** In a case with 5 steps she passes steps 1 and 2 and fails step 3. Without her choosing it, the case is "Failed" and shows "Failed at step 3". Steps 4 and 5 stay "Not run".
- **AC6 Derived status.** With the status left out, the server decides as in the table under "Rules". A status that is better than the steps say, such as passed with a failed step, gives `422`.
- **AC7 Keyboard only.** Starting on the cycle page, Mia finishes a cycle of 5 cases in both modes, with one failure and a comment, and closes it, without a mouse.
- **AC8 Shortcuts are safe.** Shortcuts do nothing while she types in a field. They can be turned off, and this browser remembers it. `?` lists them, and every shortcut also has a visible button.
- **AC9 Nothing is lost.** When saving fails, the runner says so, stays on the case, and keeps the result and comment ready to send again. A comment also survives an expired session, as text in the case editor does. It never shows a result as saved when it is not.
- **AC10 Two testers.** Mia and Leo have the same case open. Leo saves "Passed". When Mia saves "Failed", she gets `409` and sees Leo's result. She can replace it, and the audit log keeps both. Two people who edit the name or build of a cycle get the same kind of message.
- **AC11 The same everywhere.** The same result recorded in the UI, the API and MCP gives the same stored status, failed step and step results. Only the author differs.

### Closing

- **AC12 Close and reopen.** Mia closes the cycle after a notice "3 cases were not run". Results can then no longer change (`409`). Leo can reopen it, and Mia cannot (`403`).
- **AC13 Archive.** Leo archives a cycle made by mistake. It leaves the list, its results no longer count anywhere, and it can be restored.
- **AC14 History protects cases.** A case that is in any cycle cannot be deleted (`409`), only archived. Archiving it does not change existing cycles.

### Access

- **AC15 Roles, isolation, audit.** Sam sees cycles and results without controls, and gets `403` for changes. A cycle cannot use a plan, suite, tag or case of another project (`404`). Creating, recording, closing, reopening, archiving and restoring write audit rows with the right `actor_ref`.
- **AC16 Large cycles.** Creating a cycle with 2,000 cases takes under 5 seconds locally. Its page loads with a fixed number of queries, and moving to the next case takes under 300 ms.

"Accept when" in `docs/slices.md` is covered by AC3 (version), AC5 and AC6 (derived), AC7 (keyboard) and AC11 (same result).

## Rules

Statuses of an execution: `not_run`, `in_progress`, `passed`, `failed`, `blocked`, `skipped`.

| Step results, first match wins | Status |
|---|---|
| Any step failed | `failed`, and `failed_step_order` is the first failed step |
| Any step blocked | `blocked` |
| Some steps not run, and at least one recorded | `in_progress` |
| All steps skipped | `skipped` |
| All steps passed or skipped | `passed` |
| All steps not run | `not_run` |

- **A given status may be worse than the steps say, never better.** This lets a tester fail a case whose steps all passed, because of something else they saw.
- **Case mode** needs a status and removes earlier step results. `failed_step_order` is optional there and must be a step of the case. `not_run` clears a result recorded by mistake.
- **No silent loss of steps:** changing the mode in the runner changes nothing yet. Before a result for the whole case replaces recorded steps, the runner asks.
- **Comment:** a result in case mode replaces the comment, and removes it if none is sent, so "Passed" never keeps the comment of an earlier failure. In steps mode a comment that is left out stays.
- **Steps mode** changes only the steps that are sent. It is not possible for a case without steps (`422`).
- **Step numbers** count the full list of the stored version, with shared steps filled in (S04).
- **One result per case and cycle.** Recording again replaces it. To test again and keep both results, start a new cycle.
- **Progress** is the number of cases that are not `not_run` or `in_progress`, out of all.
- **Locks:** creating a cycle takes the project lock, so no case can be deleted while it is being added. Recording a result does not, so testers never wait for each other. It holds the cycle, then the result, so none can slip in while the cycle is being closed.
- A cycle has 1 to 2,000 cases. They follow the order of the sources, then of the cases in them.

## Data model

Migration `s08`.

**`test_cycles`**: `id`, `project_id`, `name` (up to 200 characters, not unique), `description`, `target_ticket_key`, `build_ref`, `environment` (each optional, up to 100), `source_json` (what it was made from), `status` (`open`, `closed`), `is_archived`, `revision`, `created_by_ref`, `created_at`, `closed_by_ref`, `closed_at`.

**`test_executions`**: `id`, `project_id`, `cycle_id`, `test_case_id`, `case_version`, `position`, `mode` (`case`, `steps`), `status`, `step_results_json`, `failed_step_order`, `comment`, `revision`, `executed_by_ref`, `executed_at`.
- Unique `(cycle_id, test_case_id)`.
- Foreign keys to the cycle and to the case version, both including the project.
- A partial index on executions that have a `failed_step_order`.

`retry_count` comes with S10, which is the first slice to use it.

## API

Under `/api/v1/projects/{project_id}`.

| Request | Lowest role | Success |
|---|---|---|
| `GET /cycles?status=&archived=false&limit=50&cursor=` | viewer | `200` `{items, total, next_cursor}` with counts by status, newest first |
| `POST /cycles/preview` `{plan_id, suite_ids, tags, tag_match, case_keys, include_drafts, manual_only}` | qa_engineer | `200` `{total, drafts_left_out, automated_left_out, archived_left_out}` |
| `POST /cycles` with the same sources and the cycle's fields | qa_engineer | `201` cycle |
| `GET /cycles/{id}` | viewer | `200` cycle with counts by status |
| `PATCH /cycles/{id}` `{revision, ...}` | qa_engineer | `200` cycle. Name, description, ticket, build and environment only. |
| `POST /cycles/{id}/close` | qa_engineer | `200` cycle |
| `POST /cycles/{id}/reopen`, `/archive`, `/restore` | qa_lead | `200` cycle |
| `GET /cycles/{id}/executions?status=&limit=100&cursor=` | viewer | `200` list in order, without steps |
| `GET /executions/{id}` | viewer | `200` execution with the stored version's preconditions and steps |
| `PATCH /executions/{id}` | qa_engineer | `200` execution |

```json
{
  "revision": 3,
  "mode": "steps",
  "step_results": [
    {"order": 1, "status": "passed"},
    {"order": 3, "status": "failed", "comment": "The total is 0.00"}
  ],
  "comment": "Only with a saved card"
}
```

Without `revision`, a result is accepted only while the case is `not_run`. So a script or agent that did not look first can never replace someone's result.

| Status | Code | When |
|---|---|---|
| `409` | `stale_revision` | The result or cycle changed since `revision`, or there already is one and `revision` is missing |
| `409` | `conflict` | The cycle is closed or archived |
| `422` | `validation_error` | No cases in the chosen sources, over 2,000 cases, an unknown step, or a status better than its steps |

## MCP

| Tool | Input | Lowest role |
|---|---|---|
| `create_test_cycle` | as `POST /cycles` | qa_engineer |
| `get_cycle_summary` | `cycle_id` | viewer |
| `record_test_execution` | `cycle_id`, `key`, `status`, `comment`, `failed_step_order`, `revision` | qa_engineer |
| `record_step_results` | `cycle_id`, `key`, `step_results`, `status`, `comment`, `revision` | qa_engineer |

The summary has the counts, the failed and blocked cases with their failed step and comment, and up to 100 keys that were not run. Both recording tools return the new `revision`.

## Screens

| Screen | Address | What it shows |
|---|---|---|
| Cycles | `cycles` | Name, build, environment, ticket, progress, results, date. Open, Closed, Archived. |
| Cycle builder | `cycles/new` | Name, details, sources, and the live number of cases. "Start a cycle" on a plan or suite opens it filled in. |
| Cycle | `cycles/12` | Progress with counts, the cases with their results, a filter by status, "Run", "Close" |
| Runner | `cycles/12/run/TC-1` | One case: preconditions, steps, result, comment, position such as "3 of 34", previous and next |

Shortcuts in the runner: `P` pass, `F` fail, `B` blocked, `S` skip, `N` next case, `Shift+N` previous case, `M` change mode, `C` comment, `?` help. `Ctrl+Enter` saves from the comment field. In steps mode, the up and down arrows choose a step, and `P`, `F`, `B` and `S` apply to it and move on. In case mode, `F` and `B` open the comment before saving. `C` comments on the chosen step in steps mode, and on the case in case mode. The runner goes to the next case that is not run or in progress after a result in case mode, and in steps mode once every step has a result. Before that, for example after a failed step, `N` goes on.

| Screen | Empty | Loading | Error |
|---|---|---|---|
| Cycles | Explains cycles, with "New cycle" for those who may | "Loading cycles" | "Try again" |
| Builder | "Choose at least one plan, suite, tag or case". No match: "These sources have no cases". | The number of cases is marked as updating | Messages at the fields. What was typed stays. |
| Cycle | The filter has no cases: "No case has this result" | "Loading the cycle" | "Cycle not found" with a link to the list |
| Runner | A case without steps: "This case has no steps", in case mode only. After the last case: "All cases have a result", with "Close the cycle". | "Loading the test case" | AC9 and AC10. A closed cycle shows results read-only. |

A viewer opens the runner page read-only.

## Also changes

- `ROLE_ABILITIES`, and sample data: one closed cycle with all kinds of results, one cycle halfway, and one not started.

## Out of scope

- Files and screenshots (S09), automated results, retries and durations (S10), charts across cycles (S12).
- Assigning cases to testers, and time tracking.
- Adding or removing cases in a running cycle, and moving a result to a newer case version.
- Creating defects in Jira or another tracker.
- Working offline.

## Open questions

1. **What does "create a cycle from a ticket" mean?** The guide wants it, but only S11 links cases to tickets. Suggested: here the ticket is a label on the cycle. S11 then adds "cases linked to this ticket" as a source.
2. **Are drafts included?** Suggested: no, unless ticked, and the number left out is always shown. New cases start as drafts, so a team that never sets "active" would see empty cycles without that message.
3. **One result per case and cycle, or all attempts?** Suggested: one, with earlier ones in the audit log. A second round is a new cycle.
4. **Who can close a cycle?** Suggested: QA engineers close, and only leads and admins reopen or archive.
5. **Must a case be approved to be run?** Suggested: no. Making it a rule would force the review process on teams that do not use it.
6. **How are automated cases left out of a manual cycle?** Suggested: a tick "Manual cases only" in the builder, off at first, with the number left out always shown. Without it, a tester would step through cases that a pipeline runs. A suite can filter by kind, but tags, static suites and hand-picked cases cannot.

## Answers

The user approved the spec on 2026-12-31 and accepted all six suggestions:

1. The ticket is a label on the cycle. S11 adds the cases linked to it as a source.
2. Drafts are left out unless ticked, and the number left out is always shown.
3. One result per case and cycle, with earlier ones in the audit log. A second round is a new cycle.
4. QA engineers close a cycle. Only leads and admins reopen or archive it.
5. A case does not have to be approved to be run.
6. "Manual cases only" is a tick in the builder, off at first, with the number left out shown.
