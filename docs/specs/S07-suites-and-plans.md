# S07 Suites and plans

Status: approved by the user on 2026-12-31, with every suggested answer under "Open questions". Written on 2026-12-29. Checked on 2026-12-31 against the finished S01 to S05. `/build` checks it again against the slices it needs.

## Who it is for

- **QA leads and admins** group cases into suites, by hand or with a filter, and gather suites into a plan such as "Release 2.4".
- **Everyone else in the project** sees which cases belong to a suite or plan.
- **AI agents** read suites and active plans.

S08 uses suites and plans to start a test cycle.

## Acceptance criteria

The examples use "Web shop" with Leo (QA lead), Mia (QA engineer) and Sam (viewer).

### Suites

- **AC1 Static suite.** Leo creates the suite "Checkout smoke", adds `TC-5`, `TC-1` and `TC-3` in that order, and sees them in that order after a reload. He can move and remove cases with the keyboard alone.
- **AC2 Dynamic suite.** Leo creates "All payments" with the filter tag `payments` and priority `high` or `critical`. The builder shows the number of matching cases and the first 10 while he changes the filter.
- **AC3 Same as search.** For the same filter, a dynamic suite has exactly the cases that the search in S03 finds.
- **AC4 Picks up new cases.** Mia tags `TC-9` with `payments` and sets it to `high`. It is in "All payments" without anyone editing the suite. When the tag is removed, the case is gone from it.
- **AC5 Archived cases.** Archiving `TC-1` removes it from the cases and the count of every suite. When it is restored, it is back in "Checkout smoke" in its old place.
- **AC6 Tags in filters.** Renaming the tag `payments` keeps the suite working. Deleting it gives `409` with the names of the suites that use it.
- **AC7 Deleting a case.** Deleting a case that is in a static suite gives `409` with the name of the suite.

### Plans

- **AC8 Plan.** Leo creates "Release 2.4" with the suites "Checkout smoke" and "All payments" in that order. It shows each suite with its number of cases, and the total. A case in both suites counts once.
- **AC9 Archived suite.** An archived suite stays in its plans, is marked "Archived, not included", and adds no cases.

### Everyday use

- **AC10 Archive and restore.** Suites and plans can be archived and restored. While archived they cannot be edited (`409`). Nothing is deleted.
- **AC11 Two people at once.** Saving an outdated suite or plan gives `409` `stale_revision`, and what was typed stays in the form.
- **AC12 Roles, isolation, audit.** Mia and Sam can see suites and plans, and get `403` for changes. A suite cannot contain a case, tag or suite of another project: the answer is `404`, as if it did not exist. Each change writes an audit row.
- **AC13 Speed.** The suite list with 50 dynamic suites and 2,000 cases loads in under 1 second locally.
- **AC14 MCP.** `tms://web-shop/suites` lists the suites that are not archived with their type, filter and number of cases. `tms://web-shop/active-plans` lists the plans that are not archived with their suites. A token of another project gets "not found".

"Accept when" in `docs/slices.md` is covered by AC3 and AC4 (dynamic), AC1 (order) and AC5 (archived).

## Rules

- **Names:** required, up to 200 characters, unique in the project for suites and for plans, archived ones included. Description up to 2,000 characters.
- **Type:** `static` or `dynamic`, chosen when creating the suite. It cannot change later.
- **Filter:** `q`, `tags`, `tag_match`, `priority`, `kind`, `status`, with the meaning they have in S03, including typing mistakes in `q`. An empty filter matches every case, and the builder says so.
- **Order of cases:** static suites keep the lead's order. Dynamic suites show the oldest case first.
- **Sizes:** up to 2,000 cases in a static suite and 50 suites in a plan.
- **Active plan:** a plan that is not archived.
- **Locks:** saving a suite or plan takes the project lock, as deleting a case or a tag does. So a suite can never be saved with a case or tag that is being deleted at that moment.

## Data model

Migration `s07`. `docs/slices.md` names two tables. The two link tables are needed to keep the order and to let the database refuse links between projects.

**`test_suites`**: `id`, `project_id`, `name`, `description`, `type`, `filter_json` (dynamic only, checked by a constraint), `is_archived`, `revision`, and who created and changed it and when. `filter_json` stores tag ids, so a rename does not break it.

**`test_suite_cases`**: `project_id`, `suite_id`, `test_case_id`, `position`.

**`test_plans`**: `id`, `project_id`, `name`, `description`, `is_archived`, `revision`, and who created and changed it and when.

**`test_plan_suites`**: `project_id`, `plan_id`, `suite_id`, `position`.

## API

Under `/api/v1/projects/{project_id}`.

| Request | Lowest role | Success |
|---|---|---|
| `GET /suites?archived=false` | viewer | `200` list with `case_count`, by name |
| `POST /suites` `{name, description, type, filter or case_keys}` | qa_lead | `201` suite |
| `GET /suites/{id}` | viewer | `200` suite |
| `GET /suites/{id}/cases?limit=50&cursor=` | viewer | `200` `{items, total, next_cursor}` |
| `POST /suites/preview` `{filter}` | viewer | `200` `{total, items}` with the first 10 cases |
| `PATCH /suites/{id}` `{revision, ...}` | qa_lead | `200` suite. `case_keys` replaces the whole list. |
| `POST /suites/{id}/archive`, `POST /suites/{id}/restore` | qa_lead | `200` suite |
| `GET /plans?archived=false`, `GET /plans/{id}` | viewer | `200` with suites, their counts and the total of different cases |
| `POST /plans` `{name, description, suite_ids}`, `PATCH /plans/{id}` | qa_lead | `201`, `200` plan |
| `POST /plans/{id}/archive`, `POST /plans/{id}/restore` | qa_lead | `200` plan |

A static suite returns its archived cases separately as `archived_case_keys`. Saving a new list keeps them at the end unless the request names them, so nobody drops them without knowing.

| Status | Code | When |
|---|---|---|
| `404` | `not_found` | A suite, plan, case or tag is not in this project |
| `409` | `conflict` | The name is taken, or the suite or plan is archived |
| `409` | `stale_revision` | It changed since `revision` |
| `422` | `validation_error` | A filter for a static suite, cases for a dynamic one, the same case or suite twice, or a limit exceeded |

## MCP

Resources only: `tms://{project_slug}/suites` and `tms://{project_slug}/active-plans`, for every role.

## Screens

| Screen | Address | What it shows |
|---|---|---|
| Suites | `suites` | Name, type, number of cases, last change. Current and Archived. "New suite" for leads and admins. |
| Suite | `suites/3` | The filter in words, such as "Tagged payments, priority high or critical", and the cases |
| Suite builder | `suites/new`, `suites/3/edit` | Static: find cases with the S03 search, add and order them. Dynamic: the S03 filters with a live count. |
| Plans | `plans` | Name, number of suites and cases. Current and Archived. |
| Plan and builder | `plans/2`, `plans/new`, `plans/2/edit` | Suites in order with their counts, and the total |

| Screen | Empty | Loading | Error |
|---|---|---|---|
| Suites, Plans | Explains what they are for and the difference between static and dynamic | "Loading suites", "Loading plans" | "Try again" |
| Suite | "No cases match this filter today", or "No cases yet" | "Loading the suite" | "Suite not found" with a link to the list |
| Builder | The live count shows 0 in a neutral way, and saving is allowed | The last count stays, marked as updating | A failed count does not block saving. What was typed stays. |

"Save as suite" on a filtered case list opens the builder with that filter.

## Also changes

- The S03 rule for deleting a tag and the S02 rule for deleting a case (AC6, AC7).
- `ROLE_ABILITIES`, and sample data: one static and two dynamic suites, and one plan.

## Out of scope

- Suites inside suites, folders, and suites that mix a filter with hand-picked cases.
- Filtering by review state, such as "only approved cases". The search has no such filter yet, and suites use the same filters.
- Dates, owners and progress of a plan. Progress belongs to cycles (S08).
- Deleting suites and plans.
- MCP tools that create suites or plans.

## Open questions

1. **Who can create suites and plans?** Suggested: QA leads and admins, as `docs/slices.md` says "a lead groups cases". QA engineers can still start a cycle from any suite in S08.
2. **Should a suite's text search tolerate typing mistakes, as search does?** Suggested: yes, so that the search screen and the suite always agree. The live count shows unwanted matches, and tags are more exact.
3. **Are a name and suites enough for a plan?** Suggested: yes for now. Dates and owners can follow when someone misses them.

## Answers

The user approved the spec on 2026-12-31 and accepted all three suggestions:

1. QA leads and admins create suites and plans.
2. The text filter of a suite tolerates typing mistakes, as search does.
3. A plan has a name, a description and suites. Dates and owners can follow later.
