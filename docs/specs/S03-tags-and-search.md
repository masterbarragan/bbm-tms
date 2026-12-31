# S03 Tags and search

Status: approved by the user on 2026-12-29, with every suggested answer under "Open questions". Written before S02 was built. `/build` checks it against the finished S02 first.

## Who it is for

- **Everyone in a project, viewers included,** finds a case by its key, by words in it, by a mistyped title or by tags.
- **QA engineers** tag cases, one at a time or many at once.
- **QA leads and admins** keep the tag list tidy: rename and delete.
- **AI agents** search cases and read the tag list through MCP.

## Acceptance criteria

The examples use "Web shop" with Leo (QA lead), Mia (QA engineer) and Sam (viewer).

### Finding cases

- **AC1 Key first.** Searching `tc-1` shows `TC-1` first, before `TC-10` and before a case that only mentions "TC-1" in a step.
- **AC2 Words.** Searching `saved card` finds cases with both words in the title, preconditions or steps. Matches in the title come before matches elsewhere. The last word may be unfinished: `saved ca` finds the same case.
- **AC3 Typing mistakes.** Searching `pay wiht a savd card` still finds "Pay with a saved card". Capitals and accents make no difference: `contrasena` finds "Restablecer la contraseña".
- **AC4 Tags, all or any.** With `TC-1` tagged `smoke` and `payments`, `TC-2` tagged `smoke` and `TC-3` tagged `payments`, filtering by both tags gives only `TC-1` with "all", and all three with "any".
- **AC5 Filters together.** Tags, priority, kind, status and words narrow the same list. Several values of one field mean "any of these". The filters are in the address, so a reload or a shared link shows the same list.
- **AC6 Paging.** Reading all results 50 at a time neither skips nor repeats a case that did not change meanwhile, with and without words, and in every sort order. A cursor used with other filters gives `422`.
- **AC7 Sorting.** Without words the list is newest first and can be sorted by last change, title or priority. With words the default is best match.
- **AC8 Fast enough.** With 2,000 seeded cases and fresh statistics, `EXPLAIN` of a word search, a mistyped title search and a tag filter uses the new indexes, without forcing the planner. Each search answers in under 300 ms on the local database.

### Quick search

- **AC9 `Ctrl+K`.** In any project page, `Ctrl+K` (`Cmd+K` on a Mac) or the "Search" button opens a search box. It shows up to 8 cases while typing, arrows choose, Enter opens the case, and Escape closes it and puts the focus back. "See all results" opens the list with the same words. An older answer never replaces a newer one.

### Tags

- **AC10 Tag a case.** In the editor Mia picks existing tags or types a new one. `Smoke Test` is saved as `smoke test`. Tags show in the list and on the case. Changing only tags does not make a new version.
- **AC11 Many at once.** Mia selects 30 cases in the list, adds `regression` and removes `old`. Either all 30 change or none. Cases that already fit are left alone and the message says so, such as "28 cases changed, 2 already fit."
- **AC12 Rename.** Leo renames `smok` to `smoke test`, and every case shows the new name. Renaming to a name that exists gives `409`.
- **AC13 Delete.** Deleting an unused tag asks for confirmation. A tag on 12 cases answers `409` until Leo confirms a message that says "12 cases have this tag". It then disappears from all of them, archived ones included, and no case is deleted.

### Access

- **AC14 Roles.** Sam can search and see tags, but has no controls to change them, and the API answers `403`. Mia gets `403` for renaming and deleting tags. API tokens get `403` for deleting a tag whatever their role.
- **AC15 Isolation.** Search, tags and the MCP resource never return anything from another project. Two projects can have the same tag name.
- **AC16 Audit.** Each case whose tags change, and each tag created, renamed or deleted, writes an audit row with the right `actor_ref`.
- **AC17 MCP.** `search_test_cases` gives the same cases in the same order as the API for the same input. `tms://web-shop/tags` lists the tags with their number of cases. A token of another project gets "not found" for it.

"Accept when" in `docs/slices.md` is covered by AC1 and AC3 (ranking and typos), AC4 (tag match), AC6 (paging) and AC8 (indexes).

## Rules

- **Tag names:** 1 to 50 characters, stored in small letters, with outer spaces removed and inner spaces reduced to one. No commas, so that CSV stays simple. A case has at most 20 tags.
- **Order of results with words:** exact key, key that starts with the text, words in key or title, words elsewhere, similar title. Inside each group the better score comes first, then the newer case.
- **All words must match,** except in the "similar title" group. There is no stemming, because the guide sets the `simple` dictionary: `card` does not find `cards` unless it is the last word.
- **Revision:** every change of a case's tags raises its `revision`, also when a tag is renamed or deleted. An editor that was open at that time gets the "someone changed this" message from S02 instead of bringing the old tag back.
- Old versions do not record tags.

## Data model

Migration `s03`. It also creates the `pg_trgm` extension.

**`tags`**: `id`, `project_id`, `name`, `created_at`. Unique `(project_id, name)` and `(project_id, id)`.

**`test_case_tags`**: `project_id`, `test_case_id`, `tag_id`. Primary key `(test_case_id, tag_id)`, an index on `(tag_id, test_case_id)`, and foreign keys that include `project_id`, so a case can never have another project's tag.

**`test_cases`** gains:
- `search_title` and `search_body`: the title, and the preconditions with all step text, in small letters without accents. The case service writes them in the same place where it writes a version. `search_body` is cut at 100,000 characters, because PostgreSQL limits the size of a `tsvector`.
- `search_vector`: generated from the key, `search_title` and `search_body` with the `simple` dictionary.
- GIN index on `search_vector`, GIN trigram indexes on `search_title` and `key_code`.

The migration fills the new columns for cases that exist.

## API

All under `/api/v1/projects/{project_id}`.

| Request | Lowest role | Success |
|---|---|---|
| `GET /test-cases/search` | viewer | `200` `{items, total, next_cursor}` with the same items as the S02 list, plus `tags` |
| `POST /test-cases/bulk-tags` `{keys, add, remove}` | qa_engineer | `200` `{changed, unchanged}`, up to 500 keys |
| `GET /tags` | viewer | `200` list of `{id, name, case_count}` by name |
| `POST /tags` `{name}` | qa_engineer | `201` tag |
| `PATCH /tags/{id}` `{name}` | qa_lead | `200` tag |
| `DELETE /tags/{id}?remove_from_cases=false` | qa_lead, signed-in users only | `204` |

Search parameters: `q` (up to 200 characters), `tags` (repeatable), `tag_match=all|any` (default `all`), `priority`, `kind`, `status` (each repeatable), `archived=false`, `sort=relevance|newest|updated|title|priority`, `limit` 1 to 100, `cursor`.

A case gains `tags`, a list of names. `POST` and `PATCH` on cases accept it, `PATCH` replaces the whole list, and unknown names create tags.

| Status | Code | When |
|---|---|---|
| `404` | `not_found` | A key in a bulk change, or a tag, is not in this project. Nothing changes. |
| `409` | `conflict` | The tag name exists, the tag is in use and `remove_from_cases` is false, or a bulk change includes an archived case |
| `422` | `validation_error` | An unknown filter value, a bad tag name, over 20 tags on a case, `sort=relevance` without `q`, or a cursor that does not fit |

A tag in the search filter that does not exist gives no results, not an error.

## MCP

| Tool or resource | Input | Lowest role |
|---|---|---|
| `search_test_cases` | the search parameters above, `limit` up to 50 | viewer |
| `tms://{project_slug}/tags` | none | viewer |

`create_test_case` and `update_test_case` accept `tags`. The server now offers five tools.

## Screens

| Screen | Address | What changes |
|---|---|---|
| Cases list | `cases?q=&tag=...` | Search field, filters for tags, priority, kind and status, sort, "Clear filters", checkboxes with a bar for bulk tagging |
| Quick search | dialog on every project page | AC9 |
| Tag manager | `tags` | Names with the number of cases, each a link to the filtered list. New, rename and delete for those who may. |
| Case and editor | as in S02 | Tags shown and edited |

| Screen | Empty | Loading | Error |
|---|---|---|---|
| Cases list | "No cases match" with "Clear filters". A project without cases keeps the S02 text. | Earlier results stay visible and are marked as updating | "Try again", with the filters kept |
| Quick search | Before typing: a hint. No match: "No cases match" and the words typed. | "Searching" | "Search failed. Try again." in the box |
| Tag manager | Explains what tags are for | "Loading tags" | "Try again" |

Selecting covers loaded rows only, and the selection is cleared when the filters change. The number of results is announced to screen readers.

## Also changes

- `ROLE_ABILITIES`, and sample data: about 8 tags on the sample cases, and one case with an accent in the title.
- A test helper creates 2,000 cases for AC8. It is not part of `seed`.

## Out of scope

- Saved filters. Dynamic suites (S07) do that.
- Merging two tags, tag colours, and tag groups.
- Search across projects, quotes, `OR` and other search operators.
- Filter by review status (S05), latest result or requirement.
- Selecting all results at once beyond the loaded rows.

## Open questions

1. **Who can create new tags?** Suggested: QA engineers, by typing one on a case. Only leads rename and delete.
2. **What happens to a tag in use when it is deleted?** Suggested: it is refused at first, and removed from all cases after an explicit confirmation.
3. **Should search ignore accents?** Suggested: yes. This needs the extra `search_title` column, which the guide does not mention.
4. **Is it fine that whole words must match, without stemming?** Suggested: yes. It works the same for English and Spanish titles, and the last word may be unfinished.

## Answers

The user approved the spec on 2026-12-29 and accepted all four suggestions:

1. QA engineers can create tags. Only leads and admins rename and delete them.
2. Deleting a tag in use is refused at first, and removes it from all cases after an explicit confirmation.
3. Search ignores accents, with the extra `search_title` column.
4. Whole words must match, without stemming. The last word may be unfinished.

## Checked against the finished S02, 2026-12-29

Nothing in this spec contradicts S02. Points that S02 settled later and that apply here:

- Tags count as a detail, like the priority. "Replace with mine" keeps the latest saved tags unless the user changed them too. If both did, the message shows both lists first, and the user's wins.
- Text kept after an expired session includes the tags.
- MCP tools refuse arguments they do not know.
- The message after saving a case also covers a change of tags only: saved, without a new version.

## Feedback

**2026-12-30:** "Fix them first", about the six minor problems P1 to P6 in `docs/uat/runs/S03-run-01.md`. All six are bugs, not new requirements, so the acceptance criteria stay as they are.

**2026-12-30:** "Leave them for later", about the three minor problems P7 to P9 in `docs/uat/runs/S03-run-02.md`. They stay open and do not hold up this slice: the list can shift after a bulk change at 1024 px, nothing in view says that a change was refused after losing the role, and the message on the tags page is out of sight on a phone.

## Checked by hand, 2026-12-30

The user tried the tags field in their own browser, because test tools cannot operate the browser's own list (UAT-S03-08, step 2): "autocomplete from the browser offers the existing tags, if I write a new one, it creates a new one". Asked about the keyboard, they added: "arrow down and Enter picks the full tag". Both work.
