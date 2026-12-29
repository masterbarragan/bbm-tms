# S02 Test cases and versions

Status: approved by the user on 2026-12-29, with every suggested answer under "Open questions".

## Who it is for

- **QA engineers** write test cases with ordered steps, edit them, archive them and look back at earlier versions.
- **QA leads and admins** can also delete a case that was created by mistake.
- **Viewers** read cases and their history.
- **AI agents** read, create, update and archive cases through MCP.

Afterwards a team can keep its test cases in the TMS. Finding cases by words or tags comes in S03, so this slice only pages through the list.

## Acceptance criteria

The examples use the sample project "Web shop" with Leo (QA lead), Mia (QA engineer) and Sam (viewer).

### Writing cases

- **AC1 Create.** Mia creates a case with the title "Pay with a saved card" and 3 steps, and leaves the key empty. She lands on the page of the new case, which has the next free key, such as `TC-1`, version 1, and the steps in the order she gave them.
- **AC2 Own key.** Mia enters the key `shop-101`. The case is saved as `SHOP-101`. A second case with `SHOP-101` in Web shop is refused with `409` and the message under the key field. The same key works in the project "Mobile app". Automatic numbering skips keys that are taken.
- **AC3 Steps.** In the editor Mia can add a step at the end, insert one below another, move a step up or down, and remove one, using only the keyboard. After each action the focus is on a sensible control, and the steps are numbered 1, 2, 3 without gaps.
- **AC4 Mistakes.** An empty title, a step without an action, or a badly formed key shows a message under that field, puts the focus there, and sends nothing.

### Versions

- **AC5 New version.** Changing the title, preconditions or steps of a case at version 1 makes version 2. Version 1 still shows exactly what it showed before. An SQL `UPDATE` on a stored version fails.
- **AC6 No new version.** Changing only the priority, kind or status keeps the version number. Saving without any change writes nothing, not even an audit row.
- **AC7 History.** The case page lists every version, newest first, with its number, author and time. Opening version 1 shows it read-only with a notice that it is not the current version and a link to the current one.

### Two people at once

- **AC8 No silent overwrite.** Mia and Leo open the same case at version 1. Leo saves. When Mia saves, nothing of Leo's changes: the server answers `409` with the code `stale_revision`, and Mia sees that Leo changed the case, with everything she typed still in the form. She can open the latest version in a new tab or choose "Replace with mine", which saves hers on top and keeps Leo's version in the history. The same applies when only the priority, kind or status changed.

### Archive and delete

- **AC9 Archive and restore.** Archiving `TC-1` removes it from the default list. It appears under "Archived", keeps its key and history, and cannot be edited (`409`) until it is restored. Restoring puts it back in the default list, unchanged.
- **AC10 Delete.** Leo can delete a case that is still at version 1, after a confirmation that names it. A case with version 2 or higher answers `409` with a message that suggests archiving. The key of a deleted case is not handed out again by automatic numbering.

### Access

- **AC11 Roles.** Sam sees the list, cases and versions, but no controls that change them, and the API answers `403` to every change. Mia gets `403` for deleting. API tokens get `403` for deleting whatever their role.
- **AC12 Isolation.** Someone outside the project gets `404` "Project not found." from every new route. A key that exists only in another project gives `404` "Test case not found."
- **AC13 Audit.** Create, update, archive, restore and delete each write one audit row with the right `actor_ref`, such as `user:3` or `agent:claude`, in the same transaction.

### AI agents

- **AC14 MCP.** With a QA engineer token, an agent can create a case, read it, update it and archive it. The case page names the agent as the author. An update with an old revision is refused and changes nothing. With a viewer token only reading works. The server offers exactly four tools, and none of them deletes.

### Everyday use

- **AC15 Long lists.** With 2,000 cases, the first page of 50 shows with the total count, and "Load more" reaches all of them without skipping or repeating a case that existed at the start. The list is read with a fixed number of queries, whatever its length.
- **AC16 Unsaved work.** Leaving the editor with unsaved changes asks first. If the session expires while Mia is editing, her text is back in the editor after she signs in again in the same tab. Nobody else who signs in on that tab sees it, and signing out removes it.
- **AC17 Clear format messages (P7 from S01).** A project slug of `Web_Shop` or a token name of `Gitlab CI` shows "Use small letters, numbers and single hyphens, such as web-shop." under the field.

"Accept when" in `docs/slices.md` is covered by AC2 (keys), AC5 (versions), AC8 (overwriting), AC9 (archive), and AC10 and AC14 (delete).

## Fields

| Field | Rules | New version when changed |
|---|---|---|
| Key | 3 to 50 characters. Letters, numbers and hyphens, starting with a letter, containing a hyphen and ending in a number, such as `TC-1` or `SHOP-T101`. Stored in capitals. Cannot change after creation. | n/a |
| Title | Required, up to 200 characters | yes |
| Preconditions | Optional, up to 5,000 characters | yes |
| Steps | 0 to 100. Each has an action (required), test data and an expected result (both optional), up to 2,000 characters each | yes |
| Priority | `low`, `medium` (default), `high`, `critical` | no |
| Kind | `manual` (default), `automated` | no |
| Status | `draft` (default), `active` | no |

All text is plain text. Line breaks are kept, and nothing typed is ever run as HTML.

## Data model

Migration `s02`.

**`projects`** gains `last_case_number` (default 0), which feeds automatic keys and never goes down.

**`test_cases`**: `id`, `project_id`, `key_code`, `title`, `priority`, `kind`, `status`, `is_archived`, `current_version`, `revision`, `created_by_ref`, `created_at`, `updated_by_ref`, `updated_at`.
- Unique `(project_id, key_code)`, and `(project_id, id)` for the foreign key below.
- Check constraints for priority, kind and status.
- An index that serves the list: project, archived, newest first.

**`test_case_versions`**: `project_id`, `test_case_id`, `version`, `title`, `preconditions`, `steps_json`, `created_by_ref`, `created_at`.
- Primary key `(test_case_id, version)`.
- Foreign key `(project_id, test_case_id)`, so a version can never belong to another project.
- A trigger refuses `UPDATE`.

`version` counts changes to the content. `revision` counts every change, including priority, archiving and restoring, and is what detects two people editing at once. The UI shows only the version.

Updates, archiving and deleting lock the case row first, so two requests at the same moment take turns.

## API

All under `/api/v1/projects/{project_id}/test-cases`. `{key}` works in small letters too.

| Request | Lowest role | Success |
|---|---|---|
| `GET ?archived=false&limit=50&cursor=` | viewer | `200` `{items, total, next_cursor}`, newest first, without steps. `limit` is 1 to 100. |
| `POST` | qa_engineer | `201` case |
| `GET /{key}` | viewer | `200` case |
| `PATCH /{key}` | qa_engineer | `200` case |
| `POST /{key}/archive`, `POST /{key}/restore` | qa_engineer | `200` case. Repeating it changes nothing. |
| `DELETE /{key}` | qa_lead, signed-in users only | `204` |
| `GET /{key}/versions` | viewer | `200` list with `version`, `title`, `created_by`, `created_at` |
| `GET /{key}/versions/{version}` | viewer | `200` version with its preconditions and steps |

`PATCH` needs the `revision` the caller started from, plus the fields to change. Fields left out stay as they are. `steps` replaces the whole list.

A case:

```json
{
  "key": "TC-1",
  "title": "Pay with a saved card",
  "preconditions": "The customer has one saved card.",
  "steps": [
    {"action": "Open the cart", "data": "", "expected": "The total is shown"}
  ],
  "priority": "high",
  "kind": "manual",
  "status": "active",
  "is_archived": false,
  "version": 2,
  "revision": 4,
  "created_by": "Mia Engineer",
  "created_at": "2026-12-29T10:00:00Z",
  "updated_by": "claude (AI agent)",
  "updated_at": "2026-12-29T11:30:00Z"
}
```

Errors use the existing format:

| Status | Code | When |
|---|---|---|
| `403` | `forbidden` | The role is too low, or a token tries to delete |
| `404` | `not_found` | Not a member, or no such case or version in this project |
| `409` | `conflict` | The key is taken, the case is archived, or a case with history is deleted |
| `409` | `stale_revision` | The case changed since `revision` |
| `413` | `payload_too_large` | The request is over the existing 1 MB limit |
| `422` | `validation_error` | A field breaks its rules, with the field named, such as `steps.2.action`, counted from 0 |

## MCP tools

They call the same services in the token's project.

| Tool | Input | Lowest role |
|---|---|---|
| `get_test_case` | `key`, optional `version` | viewer |
| `create_test_case` | `title`, optional `key`, `preconditions`, `steps`, `priority`, `kind`, `status` | qa_engineer |
| `update_test_case` | `key`, `revision`, and the fields to change | qa_engineer |
| `archive_test_case` | `key` | qa_engineer |

The description of `update_test_case` tells the agent to read the case first, that `steps` replaces the whole list, and what to do when the revision is old.

## Screens

"Test cases" becomes the first item in the project menu and the page a project opens on. Switching project from a case leads to the other project's list.

| Screen | Address in the project | What it shows |
|---|---|---|
| List | `cases` | Key, title, priority, kind, status, version and last change. Switch between Current and Archived, kept in the address. "New case" for those who may. |
| Case | `cases/TC-1` | All fields, numbered steps, and the version history. Edit, Archive or Restore, and Delete when it is possible for this user and case. |
| Old version | `cases/TC-1/versions/1` | That version's title, preconditions and steps, read-only |
| Editor | `cases/new`, `cases/TC-1/edit` | The form with step editing |

| Screen | Empty | Loading | Error |
|---|---|---|---|
| List | No cases: explains what a case is, with "New case" for those who may. No archived cases: says so. | "Loading test cases", with the existing message about a sleeping server | "Try again". If only "Load more" fails, the loaded rows stay. |
| Case and old version | "No preconditions", "No steps yet" | "Loading the test case" | Unknown key: "Test case not found" with a link to the list. Otherwise "Try again". |
| Editor | A new case starts with one empty step. A step left completely empty is not saved. | Edit waits for the case before showing the form | Messages at the fields. AC8 for two people at once. After any failed save the text stays. An archived case offers "Restore" instead of the form, and a viewer is told that they cannot edit. |

The screens pass the automatic accessibility checks and work at 1024 px and at phone width, where the page itself does not scroll sideways.

## Also changes

- `ROLE_ABILITIES` describes what each role can now do with cases.
- `seed` adds about 12 cases to Web shop, some with several versions and one archived, and 3 to Mobile app, with `TC-1` in both. It also adds them to sample projects that exist but have no cases, so nobody has to clear their database first.
- `clear` removes the cases too, with no new code expected.

## Out of scope

- Search, tags, filters and sorting (S03), shared steps (S04), reviews and comparing versions (S05), import and export (S06), test runs (S08), evidence (S09).
- Folders. Cases are grouped by tags and suites (S03, S07).
- Going back to an old version with one click, copying a case, and changing many cases at once.
- Dragging steps, formatted text, and images in steps.
- Parameters (`parameters_json`) and custom fields (`metadata_json`).
- Changing a key. Showing the audit log.
- An agent restoring a case through MCP. A person does that.

## Open questions

1. **How do cases get their keys?** Suggested: automatic `TC-1`, `TC-2` and so on in every project, or your own key when creating, so keys from Zephyr or Qase can be kept.
2. **Which changes make a new version?** Suggested: only title, preconditions and steps. Otherwise raising a priority would undo an approval once S05 exists.
3. **Which values do the fields offer?** Suggested: priority `low`, `medium`, `high`, `critical`; kind `manual`, `automated`; status `draft`, `active`. Topics such as accessibility or evals become tags in S03.
4. **Who can delete, and what?** Suggested: QA leads and admins, only cases still at version 1, and never with an API token. Everything else is archived.
5. **Should the search and review columns wait?** `docs/slices.md` puts them in this slice, but nothing here would use them, and `CLAUDE.md` says not to build ahead. Suggested: search columns come with S03 and review columns with S05. `docs/slices.md` was corrected on approval.

## Answers

The user approved the spec on 2026-12-29 and accepted all five suggestions:

1. Keys are automatic (`TC-1`, `TC-2`), or typed when creating the case.
2. Only the title, preconditions and steps make a new version.
3. Priority `low`, `medium`, `high`, `critical`; kind `manual`, `automated`; status `draft`, `active`.
4. QA leads and admins can delete, only cases still at version 1, and never with an API token.
5. Search columns come with S03 and review columns with S05.

## Changed during the build

Not part of the text the user approved. To be confirmed at Gate 2.

- **New table `deleted_test_case_keys`** (`project_id`, `key_code`, `last_revision`), written in the same transaction as a delete. Automatic numbering uses it to skip deleted keys, so it does not depend on the audit log.
- **A key that is typed again after its case was deleted** starts at the revision after the old case's last one. An old edit is then refused with `stale_revision` and cannot land on the new case. The version still starts at 1.
- **MCP tools refuse arguments they do not know,** and name them. Before, a misspelled field was dropped without a word.
- **The sign-in page says so when unsaved text was kept** after an expired session.
- **A second mouse click at the same place on a step button is ignored** for about half a second, so a double click changes the steps once and cannot press "Save" when it moves under the pointer.
- **"Replace with mine" (AC8) keeps details the user did not touch.** Priority, kind and status take the latest saved value unless the user changed them too. If both changed the same one, the message shows both values first, and the user's wins. Title, preconditions and steps are not merged: the user's are saved on top, and only these stay in the version history.
- **Saving says what happened:** a new version, only details, or nothing changed.

## Feedback

**2026-12-29:** "Fix it first", about the save message that stays on other pages (P6 in `docs/uat/runs/S02-run-02.md`). A bug, not a new requirement: the message belongs to the page of the case that was just saved. P7, a case that opens scrolled down while the message shows, is fixed with it.

## Checked by hand, 2026-12-29

The user tried the two steps that the test browser could not, in their own browser. Both work: "Open the latest version" in a new tab (UAT-S02-08, step 5) and the question before a reload (UAT-S02-18, step 5).
