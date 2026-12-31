# S11 Traceability and RTM

Status: approved by the user on 2026-12-31, with every suggested answer under "Open questions". Written on 2026-12-29. Checked on 2026-12-31 against the finished S01 to S05. `/build` checks it again against the slices it needs.

RTM is the requirements traceability matrix: which requirement is covered by which cases, and do they pass?

## Who it is for

- **QA leads and admins** see gaps and failures by requirement before a release, and hand the matrix to others as a file.
- **QA engineers** link their cases to requirements.
- **Viewers** read the matrix.

## A gap in the plan

`docs/slices.md` lists only the table `traceability_links`. With links alone, a requirement without any case does not exist in the TMS, so the matrix could never show the most important gap. This spec therefore adds a small `requirements` table: a key, a title and a link to the ticket. See question 1.

## Acceptance criteria

The examples use "Web shop" with Leo (QA lead), Mia (QA engineer) and Sam (viewer).

### Requirements and links

- **AC1 Add requirements.** Leo pastes 20 lines such as `SHOP-812 Pay with a saved card`. The preview shows 18 new and 2 that exist. After saving, all 20 are in the matrix, the new ones as "No cases".
- **AC2 Link.** On the page of `TC-1` Mia links `SHOP-812`. On the page of `SHOP-812` she links `TC-2` and `TC-3`. Both pages show all links. Linking twice changes nothing.
- **AC3 New key while linking.** Mia links `TC-1` to `shop-900`, which is not known yet. After she confirms, it is created as `SHOP-900`.
- **AC4 Unlink.** Mia removes a link. Case, requirement and results stay. Linking never makes a new case version and never interrupts someone who is editing.

- **AC15 From tags.** Many teams already tag cases with ticket keys. Leo chooses the tags `shop-812` and `shop-900`. The preview shows 1 new requirement, 1 that exists and 38 links. After saving, the cases are linked. The tags stay, and cases tagged later are not linked on their own.

### The matrix

- **AC5 Latest result.** `TC-1` passed in cycle 11 on Monday and failed in cycle 12 on Tuesday. The matrix shows "Failed", with the cycle, build and date. A result recorded for an older case version is marked "Version 2, now 3".
- **AC6 Never run.** A case without a result shows "Not run". Its requirement shows "Incomplete" and never "Passing", also when all its other cases passed. A case that waits in an open cycle does not hide its earlier result.
- **AC7 State of a requirement.** Each requirement shows one state as in the table under "Rules", and the counts above the matrix are right for the filters in use.
- **AC8 Filters.** The matrix can be filtered by state, words, environment, build and cycle. With the environment `staging`, only results from `staging` count, so a case that ran only in production shows "Not run". The filters are in the address.
- **AC9 Archived.** Archived cases do not count, so a requirement that has only archived cases shows "No cases". Results of archived cycles do not count.
- **AC10 Export.** The CSV and JSON files have the same requirements, cases and results as the screen with the same filters, over all pages. Cells that look like formulas are made safe as in S06. If S11 is built before S06, it builds that rule and S06 reuses it.
- **AC11 Speed.** With 500 requirements, 2,000 cases and 40,000 results, a page of the matrix loads in under 1 second locally.

### Cycles from a ticket

- **AC12 Start from a requirement.** Mia creates a cycle for `SHOP-812`. It has the cases linked to it, and the ticket is filled in. The API and `create_test_cycle` accept requirement keys as a source too.

### Access

- **AC13 Roles, isolation, audit.** Sam sees everything and gets `403` for changes. Nothing can be linked across projects (`404`). Adding, changing, linking, unlinking and deleting write audit rows.
- **AC14 Delete.** Leo can delete a requirement without links. With links the answer is `409`. Mia and all API tokens get `403`. Deleting a case that is linked also gives `409`, with the requirement's key and the advice to unlink it first.

"Accept when" in `docs/slices.md` is covered by AC5, AC6 and AC10.

## Rules

| State, first match wins | When |
|---|---|
| No cases | No linked case that is not archived |
| Failing | The latest result of any case is failed |
| Blocked | The latest result of any case is blocked |
| Incomplete | Any case was never run, or was skipped |
| Passing | Every case passed |

- **Latest result:** the one recorded last, among cycles that are not archived and fit the filters. `not_run` and `in_progress` are not results.
- **Keys:** 1 to 50 letters, numbers, `-`, `_`, `.` or `/`, stored in capitals. They need not look like Jira keys.
- **Locks:** linking, and deleting a requirement, take the project lock, as deleting a case does. So no link can point to something that is just being deleted.
- **Title:** up to 200 characters, may be empty. **Address:** starts with `http://` or `https://`, may be empty.

## Data model

Migration `s11`.

**`requirements`**: `id`, `project_id`, `key`, `title`, `url`, `created_by_ref`, `created_at`. Unique `(project_id, key)`.

**`traceability_links`**: `project_id`, `requirement_id`, `test_case_id`, `created_by_ref`, `created_at`. Primary key `(requirement_id, test_case_id)`, foreign keys that include the project, and an index for the way back from the case.

An index on `test_executions` serves the latest result of each case. S12 needs the same rule and index. Whichever is merged second uses what the first one built, so the two can never disagree.

## API

Under `/api/v1/projects/{project_id}`.

| Request | Lowest role | Success |
|---|---|---|
| `POST /requirements/bulk` `{items, dry_run}` | qa_engineer | `200` `{created, existing}`, up to 500 items. An existing title is never overwritten. |
| `POST /requirements/from-tags` `{tag_ids, dry_run}` | qa_engineer | `200` `{created, existing, linked}`, up to 100 tags. A tag that is not a valid key gives `422` with its name. |
| `GET /requirements/{key}` | viewer | `200` requirement with its cases and their latest results |
| `PATCH /requirements/{key}` `{title, url}` | qa_engineer | `200` requirement |
| `DELETE /requirements/{key}` | qa_lead, signed-in users only | `204` |
| `PUT /requirements/{key}/cases/{case_key}` | qa_engineer | `204` |
| `DELETE /requirements/{key}/cases/{case_key}` | qa_engineer | `204` |
| `GET /test-cases/{key}/requirements` | viewer | `200` list |
| `GET /reports/rtm?state=&q=&environment=&build=&cycle_id=&limit=50&cursor=` | viewer | `200` `{summary, items, next_cursor}`, by key |
| `GET /reports/rtm/export?format=csv` or `json`, with the same filters | viewer | `200` file |

A key that contains `/` is sent encoded, and a test covers it. Errors use the existing codes: `404` for anything not in the project, `409` when deleting a linked requirement, `422` for bad keys and addresses.

The CSV has one row for each pair of requirement and case, and one row for a requirement without cases: `requirement`, `requirement_title`, `state`, `case_key`, `case_title`, `result`, `case_version`, `cycle`, `build`, `environment`, `executed_at`.

## MCP

No new tools, as the guide lists none. `create_test_cycle` accepts `requirement_keys`.

## Screens

| Screen | Address | What it shows |
|---|---|---|
| Matrix | `rtm` | Counts by state, filters, and each requirement with its cases and latest results. A requirement can be opened and closed. "Export" and "Add requirements". |
| Requirement | `rtm/SHOP-812` | Title, link to the ticket, cases with results, link and unlink, "Start a cycle" |
| Case | `cases/TC-1` | A list of its requirements, with link and unlink |
| Cycle builder | `cycles/new` | Requirements as one more source |

| Screen | Empty | Loading | Error |
|---|---|---|---|
| Matrix | Explains the matrix, with "Add requirements" for those who may. With filters: "No requirement matches" and "Clear filters". | "Loading the matrix" | "Try again", with the filters kept |
| Requirement | "No cases cover this requirement" | "Loading the requirement" | "Requirement not found" with a link to the matrix |
| Add requirements, by pasting or from tags | From tags: tags that look like a ticket key come first. "This project has no tags". | "Checking 20 lines" | Each line that cannot be read, with its number and reason |

States always have a word, not only a colour. The matrix is a real table with headers that screen readers announce. Links to tickets open in a new tab and cannot reach back into the TMS page.

## Also changes

- `ROLE_ABILITIES`, and sample data: 6 requirements, one in each state and one more.

## Out of scope

- Reading requirements, titles or states from Jira or another tracker.
- Requirements inside requirements, versions of requirements, and links to defects.
- Coverage of a single step.
- The matrix as it was on an earlier date.
- Importing links together with cases (S06).

## Open questions

1. **May I add the `requirements` table?** Suggested: yes. Without it, requirements that nobody has covered cannot be shown.
2. **Does "skipped" keep a requirement from passing?** Suggested: yes, it counts as incomplete, because nothing was tested.
3. **Does a pass on an older case version still count?** Suggested: yes, with a visible mark. The stricter option treats it as not run, which would reset coverage at every small edit.
4. **Are pasted requirements enough for now?** Suggested: yes. A connection to Jira needs its own slice and a decision about access.
5. **Should tags with ticket keys become requirements in one step?** Suggested: yes (AC15). In the user's Qase export, all 499 cases have such a tag, with 15 different keys, so the matrix would be filled at once.

## Answers

The user approved the spec on 2026-12-31 and accepted all five suggestions:

1. The `requirements` table is added.
2. A skipped case keeps its requirement from passing.
3. A pass on an older case version counts, with a visible mark.
4. Requirements are pasted in, without a connection to Jira.
5. Requirements can also be made from tags.
