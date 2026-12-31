# S12 Dashboards

Status: approved by the user on 2026-12-31, with every suggested answer under "Open questions". Written on 2026-12-29. Checked on 2026-12-31 against the finished S01 to S05. `/build` checks it again against the slices it needs.

## Who it is for

- **QA leads and admins** see in a minute whether the project is healthy and what needs attention.
- **Everyone in the project, viewers included,** sees the same numbers.
- **AI agents** read the project's health through MCP.

## Acceptance criteria

The examples use "Web shop" with Leo (QA lead) and Sam (viewer).

### Overview

- **AC1 At a glance.** The overview shows the number of cases by status and kind, the open manual cycles with their progress, the pass rate of the last 30 days, and the five most recent cycles.
- **AC2 Trend.** A chart shows passed, failed and blocked results for each day of the period. The period can be 7, 30 or 90 days. The pass rate and the chart can show all cases, only manual ones or only automated ones. Both choices are in the address.

### Priorities

- **AC3 By priority.** For each priority, the page shows how many cases there are, how many were never run, and how many have passed, failed, blocked or skipped as their latest result. Each row adds up to its number of cases.

### Health

- **AC4 Flaky.** `TC-4` has the results passed, failed, passed, failed. It is listed as flaky with these results in order. `TC-5`, with passed, passed, failed, failed, changed once and is not listed.
- **AC5 The rule is visible.** The page states the rule for "flaky" in one sentence, with the numbers it uses, next to the list.
- **AC6 Needs attention.** The page also lists cases whose latest result is failed or blocked, cases that were never run, and cases not run for more than 30 days. Each list has its total, shows the first 10, and "Show more" reaches the rest.

### Correct numbers

- **AC7 Matches a count.** On a seeded dataset with known contents, every number on all three pages equals a separate, simple SQL count written in the test.
- **AC8 Same as elsewhere.** The latest result of a case is the same here, in the traceability matrix (S11) and in its cycle. Archived cases and archived cycles count nowhere.
- **AC9 Nothing is not zero.** A project without cases explains how to start. A project with cases but no results says "No results yet" and never "0% passed". Days without results are gaps, not zeros.
- **AC10 Follow a number.** A case count opens the case list with the same filter, a cycle opens the cycle, and a listed case opens the case.

### Access and use

- **AC11 Roles and isolation.** Sam sees all three pages. Someone outside the project gets `404`. No number includes another project's data.
- **AC12 Readable for all.** Every chart has the same numbers in a table that can be opened. Results differ by more than colour. The pages pass the automatic accessibility checks in light and at phone width.
- **AC13 Speed.** With 2,000 cases and 40,000 results, each page loads in under 1 second locally, with a fixed number of queries.
- **AC14 MCP.** `get_project_health` returns the same numbers as the health page, and the rule for "flaky" in words.

"Accept when" in `docs/slices.md` is covered by AC7 (counts), AC5 (flaky rule) and AC9 (empty project).

## Definitions

These are written once in the backend, returned with the numbers, and shown in the UI.

| Term | Meaning |
|---|---|
| Result | An execution that is passed, failed, blocked or skipped, in a cycle that is not archived, of a case that is not archived |
| Latest result | The result of a case recorded last, over all environments, as in S11 |
| Pass rate | Passed divided by passed and failed. Blocked and skipped are shown next to it and do not count. |
| Not run recently | The latest result is more than 30 days old |
| Flaky | See below |
| Manual cycle | One that was not made by a pipeline (S10). Pipeline cycles are never closed, so they would fill the list of open cycles. Before S10, all cycles are manual. |
| Day | In UTC, which the page says |

**Flaky:** looking at the last 10 passed or failed results of the current case version in the same environment, the result changed from one to the other at least 2 times.

- Changing the case starts the count again, because a fixed test should not stay on the list.
- Environments are looked at separately, because a constant failure in only one of them is not flaky.
- When S10 is there, 2 or more results that passed only after a retry also make a case flaky. If S12 is merged first, S10 adds this and changes the sentence on the page.

## Data model

Migration `s12`, only if indexes are missing. No new tables, and no stored totals: numbers are counted when a page is opened. The latest result uses the code and index of S11 if it is merged first, and otherwise builds them for S11 to use.

## API

Under `/api/v1/projects/{project_id}/dashboards`. All need the viewer role.

| Request | Success |
|---|---|
| `GET /overview?days=30&kind=` | `200` case counts, open cycles, pass rate with its parts, results by day, recent cycles |
| `GET /priorities` | `200` one row for each priority, also those without cases |
| `GET /health` | `200` definitions, and for each list its total and first 10 cases |
| `GET /health/{list}?limit=50&cursor=` | `200` `{items, total, next_cursor}`. `list` is `flaky`, `failing`, `never-run` or `stale`. |

`days` is 7, 30 or 90, `kind` is `manual`, `automated` or left out, and anything else gives `422`. The pass rate is `null` when there is nothing to divide. Days without results are left out. No other errors than the existing ones.

## MCP

| Tool | Input | Lowest role |
|---|---|---|
| `get_project_health` | none | viewer |

With it the server offers all 12 tools of the guide.

## Screens

"Dashboard" becomes the first item in the project menu. A project still opens on "Test cases".

| Screen | Address | What it shows |
|---|---|---|
| Overview | `dashboard?days=30&kind=manual` | AC1 and AC2 |
| Priorities | `dashboard/priorities` | AC3 as a table with bars |
| Health | `dashboard/health` | AC4 to AC6 |

| Screen | Empty | Loading | Error |
|---|---|---|---|
| All | No cases: "Nothing to show yet", with links to create or import cases for those who may. No results: the case counts, and "No results yet" with a link to cycles. | "Loading the dashboard". Changing the period keeps the old numbers, marked as updating. | "Try again" for the page. No part shows a zero because of an error. |
| Health | "No flaky cases" with the rule, and the like for each list | as above | as above |

The pages load again when opened and on return to the tab, never on a timer.

Charts are drawn with our own small SVG components. The guide mentions a chart library, but these pages need only bars.

## Also changes

- Sample data: enough results over 30 days to show every list, including one flaky case.
- The test dataset for AC7 is fixed and separate from `seed`, so changing the samples does not break the numbers.

## Out of scope

- Dashboards across projects, and dashboards that users arrange themselves.
- Numbers by tester, scheduled reports, and export as a picture or PDF. The matrix in S11 can be exported.
- Comparing two periods or two builds.
- Marking a case as "known flaky" or leaving it out.

## Open questions

1. **Is this the right rule for "flaky"?** Suggested: at least 2 changes in the last 10 results, for the same case version and environment. With 1 change, every normal bug would count.
2. **Does "blocked" lower the pass rate?** Suggested: no. It is shown next to it, because the product was not tested.
3. **Should a project open on the dashboard?** Suggested: no, it still opens on the test cases, where most work happens.
4. **Is it fine to have no chart library?** Suggested: yes. It keeps the app small, and one can be added when a chart needs it.
5. **Should manual and automated results be told apart?** Suggested: yes, with a filter on the overview that starts at "all". A nightly pipeline adds hundreds of results a day, which would hide how the manual tests are doing.

## Answers

The user approved the spec on 2026-12-31 and accepted all five suggestions:

1. Flaky means at least 2 changes in the last 10 results, for the same case version and environment.
2. Blocked does not lower the pass rate.
3. A project still opens on the test cases.
4. No chart library.
5. The overview has a filter for manual and automated cases that starts at "all".
