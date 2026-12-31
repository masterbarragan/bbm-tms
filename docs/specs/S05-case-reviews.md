# S05 Case reviews

Status: approved by the user on 2026-12-29, with every suggested answer under "Open questions". Written before S02 was built. `/build` checks it against the finished S02 first.

## Who it is for

- **QA engineers** send a case for review and see what has to change.
- **QA leads and admins** work through a queue, compare with the last approved version, and approve or ask for changes.
- **Viewers** see whether a case is approved, and by whom.
- **AI agents** list waiting cases and give feedback.

## Acceptance criteria

The examples use "Web shop" with Leo (QA lead), Mia (QA engineer) and Sam (viewer).

### Reviewing

- **AC1 Submit.** Mia submits `TC-1` at version 2 with the comment "New payment flow". The case shows "Waiting for review" and appears in the queue with her name and the time.
- **AC2 Approve.** Leo approves version 2. The case shows "Approved, version 2, by Leo Lead" with the date, and leaves the queue.
- **AC3 Ask for changes.** Leo asks for changes, which needs a comment. The case shows "Changes requested" with his comment, and leaves the queue. After editing it, Mia submits it again.
- **AC4 An approval belongs to one version.** Mia edits the steps of the approved case. It is now at version 3 and shows "Not approved. Version 2 was approved." Version 2 still shows its approval in the history. Changing only the priority, kind, status or tags keeps the approval.
- **AC5 Edited while waiting.** Mia fixes a typo in a case that is waiting. It stays in the queue, now with the new version. If Leo still has the older version open and approves, he gets `409` `stale_version`, nothing is approved, and he is shown what changed.
- **AC6 Compare.** For a case approved at version 2 and now at version 4, the review shows the title, preconditions and steps with what was added, removed and changed since version 2. The marks use words or symbols as well as colour. A case that was never approved shows the whole version instead. Any two versions can also be compared from the case history.
- **AC7 Queue.** The queue shows only cases waiting in the current project, longest waiting first. Archived cases are left out, and return if they are restored while still waiting. After a decision the next case in the queue is one step away.
- **AC8 Comments.** Leo can comment without deciding. The case page lists every submission, comment and decision with its version, author and time. None can be edited or deleted.
- **AC9 Withdraw.** Mia can take back a case that is waiting. It leaves the queue and the history shows it.

### Access

- **AC10 Roles.** Only a QA lead or admin can approve or ask for changes. Mia gets `403` for both. Sam sees the queue and the history, and gets `403` for everything else.
- **AC11 Agents do not approve.** An API token with the QA lead role can ask for changes and comment, but approving gives `403` "Only a signed-in person can approve a case."
- **AC12 Own work.** A lead can approve a case they wrote themselves, and the approval then says "Approved by its author".
- **AC13 Isolation and audit.** Someone outside the project gets `404` "Project not found." Each action writes one audit row with the right `actor_ref`.
- **AC14 MCP.** `list_pending_reviews` returns the same cases as the queue. `submit_case_review` records feedback that shows on the case page with the agent's name.

"Accept when" in `docs/slices.md` is covered by AC4 (tied to a version), AC10 and AC11 (who approves) and AC7 (queue).

## States

| `review_status` | Shown as | Leads there |
|---|---|---|
| `none` | "Not reviewed", or "Not approved. Version 2 was approved." | A new case, a content change after an approval, or a withdrawal |
| `pending` | "Waiting for review" | Submitting |
| `changes_requested` | "Changes requested" | A lead's decision. Stays until the case is submitted again. |
| `approved` | "Approved" | A lead's decision about the current version |

- Only the current version can be submitted and decided. Only a waiting case can be decided. Comments are always possible, except on archived cases.
- Review actions do not raise the case's `revision`, because they change nothing that the editor shows. Someone who is editing is not interrupted.
- A review never changes the case's own status (`draft`, `active`).
- An approval is information. It does not stop anyone from running a case in S08.

## Data model

Migration `s05`.

**`test_cases`** gains `review_status` (default `none`), `reviewed_version` (the last approved version), `approved_by_user_id`, `approved_at`, `submitted_by_ref` and `submitted_at`, and an index for the queue on waiting cases only.

**`test_case_reviews`**: `id`, `project_id`, `test_case_id`, `version`, `action` (`submitted`, `commented`, `changes_requested`, `approved`, `withdrawn`), `comment`, `actor_ref`, `created_at`. Foreign key to the version, including the project. Rows are only ever added.

The code that writes a new version also resets `approved` to `none`. This covers every way a version can appear, including shared steps (S04) and import (S06).

## API

Under `/api/v1/projects/{project_id}`.

| Request | Lowest role | Success |
|---|---|---|
| `POST /test-cases/{key}/submit-review` `{version, comment}` | qa_engineer | `200` case |
| `POST /test-cases/{key}/withdraw-review` | qa_engineer | `200` case |
| `POST /test-cases/{key}/reviews` `{version, decision, comment}` | qa_engineer for `comment`, qa_lead for `approve` and `request_changes` | `201` review |
| `GET /test-cases/{key}/reviews` | viewer | `200` list, newest first |
| `GET /reviews/queue?limit=50&cursor=` | viewer | `200` `{items, total, next_cursor}` with key, title, priority, version, last approved version, who submitted it and when |

A case gains `review`: `{status, approved_version, approved_by, approved_at, approved_by_author}`. `comment` has up to 2,000 characters, and is required for `comment` and `request_changes`.

| Status | Code | When |
|---|---|---|
| `403` | `forbidden` | The role is too low, or a token tries to approve |
| `409` | `stale_version` | `version` is not the current one |
| `409` | `conflict` | The case is not waiting, is already waiting, is already approved at this version, or is archived |
| `422` | `validation_error` | A required comment is missing |

## MCP

| Tool | Input | Lowest role |
|---|---|---|
| `list_pending_reviews` | `limit` up to 50, `cursor` | viewer |
| `submit_case_review` | `key`, `version`, `decision` (`comment` or `request_changes`), `comment` | as in the API |

## Screens

| Screen | Address | What it shows |
|---|---|---|
| Queue | `reviews` | Waiting cases with version, priority, who submitted them and how long ago. The menu item shows the number waiting. |
| Review | `reviews/TC-1` | The comparison, the comments, and the decision for those who may. "Next" goes to the next waiting case. |
| Compare | `cases/TC-1/compare?from=2&to=4` | Any two versions |
| Case | `cases/TC-1` | Review state, "Submit for review" or "Withdraw", and the review history |

| Screen | Empty | Loading | Error |
|---|---|---|---|
| Queue | "Nothing is waiting for review" | "Loading the review queue" | "Try again" |
| Review | A case that is no longer waiting says so, with who decided, and links to the queue | "Loading the review" | "Test case not found", or "Try again". A comment that was typed stays after a failed save. |
| Compare | "These versions are the same" | "Comparing versions" | "Version not found" |

## Also changes

- `ROLE_ABILITIES`, and sample data: one case in each review state, and one approved case that was edited afterwards.

## Out of scope

- Assigning a reviewer, more than one approval, due dates, and notifications by email or chat.
- Comments on a single step, and replies to comments.
- Approving many cases at once.
- Allowing only approved cases in test runs.
- Filtering the case list by review state.

## Open questions

1. **May an AI agent approve cases?** Suggested: no. It may ask for changes and comment, and a person approves. The guide's `submit_case_review` leaves this open.
2. **May a lead approve their own case?** Suggested: yes, shown as "Approved by its author", because a project with one lead would be stuck otherwise. The stricter option refuses it.
3. **What happens when a waiting case is edited?** Suggested: it stays in the queue with the new version, and approving an outdated version is refused. The alternative sends it back to its author at each edit.

## Answers

The user approved the spec on 2026-12-29 and accepted all three suggestions:

1. AI agents can comment and ask for changes. Only a signed-in person approves.
2. A lead can approve their own case, shown as "Approved by its author".
3. A waiting case that is edited stays in the queue with its new version. Approving an outdated version is refused.

## Settled during the build

Added on 2026-12-31. The user approved these points with the slice on 2026-12-31.

- **Deleting:** a case with any entry in its review history cannot be deleted (`409` `conflict`), because AC8 says that no entry can be deleted. It can be archived. A case that was never reviewed keeps the delete rule of S02.
- **`case_created_at`:** `POST /reviews` also takes the `created_at` of the case that was read. It is required to approve, and optional otherwise. Without it, an approval could land on a new case that has the key of a deleted one.
  `submit-review` and `withdraw-review` take it too, always optional. The MCP tool does not have it.
- **`case_not_found`:** a missing test case is still a `404` with the same message, but its code is now `case_not_found`, for the API and MCP. The app needs this to tell a deleted case from a lost membership.
- **"Approved by its author"** means that the person who approves also saved that version.
- **Withdrawing:** any QA engineer can withdraw a waiting case, not only the person who submitted it.
- **After "Changes requested"** a case can be submitted again without an edit.
- **Large comparisons:** when texts are too long or too different to compare word by word, they are shown whole, the old one first, and the page says so.
