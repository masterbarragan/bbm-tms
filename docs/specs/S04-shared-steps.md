# S04 Shared steps

Status: approved by the user on 2026-12-29, with every suggested answer under "Open questions". Written before S02 was built. `/build` checks it against the finished S02 first.

## Who it is for

- **QA engineers** write a group of steps once, such as "Sign in as a customer", and use it in many cases. When the product changes, they edit it in one place.
- **QA leads and admins** can also delete a shared step that was never used.
- **Viewers** read the library and see where each one is used.
- **AI agents** see the full steps of a case, wherever they come from.

## The main decision

"An edit shows in every case" and "a stored version never changes" seem to conflict. The answer: each case version stores the full step text, and **editing a shared step makes a new version of every case that uses it**, in the same transaction. The current versions show the new text, and the old ones keep the old text.

The consequence: from S05 on, editing a shared step makes the approved cases that use it unapproved, because their content did change. The editor says how many cases are affected before saving.

## Acceptance criteria

The examples use "Web shop" with Leo (QA lead), Mia (QA engineer) and Sam (viewer).

- **AC1 Create.** Mia creates the shared step "Sign in as a customer" with 3 steps. It appears in the library with "Used in 0 cases".
- **AC2 Insert.** In the case editor Mia inserts it between her steps 1 and 2, using only the keyboard. The case shows 5 steps numbered 1 to 5, with 2 to 4 grouped under "Sign in as a customer". They cannot be edited there.
- **AC3 Edit once.** `TC-1` at version 1 and `TC-2` at version 4 use it. Mia changes its second step, after a notice "This changes 2 cases". `TC-1` is now at version 2 and `TC-2` at version 5, both with the new text. The history names Mia as the author.
- **AC4 Old versions.** `TC-1` version 1 still shows the old step text.
- **AC5 Rename.** Changing only the name makes no new versions. The new name shows everywhere, also in old versions, because it is a label and not part of the instructions.
- **AC6 All or nothing.** If one of the cases cannot be changed, such as when it would grow beyond 100 steps, nothing is saved, and a `409` names the cases (up to 10).
- **AC7 Where used.** The page of a shared step lists the cases whose current version uses it, with links, and marks archived ones. Archived cases are updated as well, so restoring one never brings back old text.
- **AC8 Delete.** Leo can delete a shared step that no case version ever used. Otherwise the answer is `409`, with a message that suggests archiving. API tokens get `403` whatever their role.
- **AC9 Archive.** An archived shared step cannot be inserted or edited. Cases that use it keep working and can still be edited. It can be restored.
- **AC10 Turn into normal steps.** In the case editor Mia can replace a shared step with a copy of its steps, which she can then edit. The shared step does not change.
- **AC11 Another project.** Saving a case with the id of a shared step from "Mobile app" gives `404` "Shared step not found." and changes nothing. The same answer is given for an id that does not exist.
- **AC12 Two people at once.** Two edits of the same shared step at the same revision: the second gets `409` `stale_revision` and keeps its text. An editor open on a case while its shared step changes gets the same message on saving. Saving cases and shared steps at the same moment never deadlocks and never loses the new text.
- **AC13 Many cases.** Editing a shared step used in 500 cases finishes in under 5 seconds locally, with a number of database statements that does not grow with the number of cases.
- **AC14 Roles and audit.** Sam sees everything and has no controls to change it (`403`). Every change writes an audit row for the shared step and one for each case that changed.
- **AC15 MCP.** `get_test_case` returns the steps in full, with the id and name of the shared step they come from.

"Accept when" in `docs/slices.md` is covered by AC3 (shows everywhere), AC4 (old versions), AC8 (`409`) and AC11 (other project).

## Rules

- **Name:** required, up to 200 characters, unique in the project, archived ones included.
- **Steps:** 1 to 50, with the same fields and limits as in S02. A shared step cannot contain another one.
- **Limits in a case:** 100 steps in total, counted after shared steps are filled in.
- **Step numbers** count the full list. S08 uses the same numbers for `failed_step_order`.
- **Locks:** shared steps are locked before cases, and cases in order of their id.

## Data model

Migration `s04`.

**`shared_steps`**: `id`, `project_id`, `name`, `steps_json`, `is_archived`, `revision`, `created_by_ref`, `created_at`, `updated_by_ref`, `updated_at`. Unique `(project_id, name)`.

**`test_case_versions.steps_json`** may now hold two kinds of entry. Existing versions need no change.

```json
[
  {"action": "Open the shop", "data": "", "expected": "The home page is shown"},
  {"shared_step_id": 4, "steps": [{"action": "Select Sign in", "data": "", "expected": ""}]}
]
```

A GIN index on `steps_json` answers "where used". Because the id sits inside JSON, no foreign key protects it: the case service checks the project, and holds a lock on the shared step until the case is saved.

## API

Under `/api/v1/projects/{project_id}/shared-steps`.

| Request | Lowest role | Success |
|---|---|---|
| `GET ?archived=false&q=&limit=50&cursor=` | viewer | `200` `{items, total, next_cursor}` with name, step count and case count, by name. `q` looks in the name. |
| `POST` `{name, steps}` | qa_engineer | `201` shared step |
| `GET /{id}` | viewer | `200` shared step |
| `PATCH /{id}` `{revision, name, steps}` | qa_engineer | `200` shared step, with `updated_cases` |
| `POST /{id}/archive`, `POST /{id}/restore` | qa_engineer | `200`. Repeating it changes nothing. |
| `DELETE /{id}` | qa_lead, signed-in users only | `204` |
| `GET /{id}/cases?limit=50&cursor=` | viewer | `200` `{items, total, next_cursor}` with key, title and `is_archived` |

In a case, a request sends `{"shared_step_id": 4}` and a response returns `{"shared_step_id": 4, "name": "...", "steps": [...]}`. Step text sent together with an id is ignored.

| Status | Code | When |
|---|---|---|
| `404` | `not_found` | No such shared step in this project |
| `409` | `conflict` | The name is taken, it is archived, it was used and cannot be deleted, or a case would exceed 100 steps |
| `409` | `stale_revision` | It changed since `revision` |
| `422` | `validation_error` | A field breaks its rules |

## MCP

No new tools. `get_test_case` returns shared steps in full. `create_test_case` and `update_test_case` accept `{"shared_step_id": 4}`, and their descriptions warn that replacing `steps` without the id removes the link.

## Screens

| Screen | Address | What it shows |
|---|---|---|
| Library | `shared-steps` | Name, number of steps, number of cases, last change. Current and Archived, search by name, "New shared step". |
| Shared step | `shared-steps/4` | Steps and where it is used. Edit, Archive or Restore, and Delete when possible. |
| Editor | `shared-steps/new`, `shared-steps/4/edit` | Name and the same step editing as in cases, with the number of cases that will change |
| Case and case editor | as in S02 | Grouped steps with a link to the shared step, "Insert shared step", "Turn into normal steps" |

| Screen | Empty | Loading | Error |
|---|---|---|---|
| Library | Explains shared steps with an example, and "New shared step" for those who may | "Loading shared steps" | "Try again" |
| Shared step | "Not used in any case yet" | "Loading the shared step" | "Shared step not found" with a link to the library |
| Insert dialog | "No shared steps yet" with a link to create one in a new tab, so the case being edited is not lost | "Loading shared steps" | "Try again" inside the dialog |

Unsaved work is protected in the same way as in the case editor (S02, AC16).

## Also changes

- `ROLE_ABILITIES`, and sample data: 2 shared steps used in 4 sample cases, and one archived.
- If S03 lands first, `search_body` includes the text of shared steps, so an edit also updates search. If S04 lands first, S03 takes care of it.

## Out of scope

- A version history of the shared step itself. The history of each case shows what changed.
- Shared steps inside shared steps, and parameters in shared steps.
- Making a shared step out of steps already written in a case.
- Sharing between projects.
- MCP tools to list or edit shared steps.

## Open questions

1. **Should editing a shared step make a new version of each case that uses it?** Suggested: yes, as described under "The main decision". The alternative, asking per case, brings back the work that shared steps should save.
2. **Who can edit a shared step?** Suggested: QA engineers, the same as cases, with the number of affected cases shown before saving. The stricter option is leads only.
3. **Is a rename a content change?** Suggested: no, so a rename never undoes approvals.

## Answers

The user approved the spec on 2026-12-29 and accepted all three suggestions:

1. Editing a shared step makes a new version of every case that uses it.
2. QA engineers can edit shared steps, and see the number of affected cases before saving.
3. A rename is not a content change and makes no new versions.
