# S09 Evidence

Status: approved by the user on 2026-12-31, with every suggested answer under "Open questions". Written on 2026-12-29. Checked on 2026-12-31 against the finished S01 to S05. `/build` checks it again against the slices it needs.

## Who it is for

- **QA engineers** attach screenshots and logs to a result, by choosing, dropping or pasting them.
- **QA leads and admins** keep evidence that must not expire.
- **Everyone in the project, viewers included,** opens evidence of past results.

Files live in Cloudflare R2 and expire after 60 days. The TMS stores only their details.

## Acceptance criteria

The examples use "Web shop" with Leo (QA lead), Mia (QA engineer) and Sam (viewer).

### Attaching

- **AC1 Attach.** Mia attaches `cart.png` and `server.log` to the failed result of `TC-1`. Both show with name, size, her name and the date on which they expire. After a reload they are still there.
- **AC2 Paste.** In the runner Mia presses `Ctrl+V` with a screenshot in the clipboard. It is attached under a name such as `screenshot-1.webp`. Pasting text into the comment still pastes text.
- **AC3 Straight to storage.** In the browser's network list the file goes to the storage address, and no request to the API contains it.
- **AC4 Limits first.** A file of 11 MB or a `.exe` file is refused with a message that names the limit or the allowed types. The API answers `422` and gives out no address. The same holds for a script that calls the API directly.
- **AC5 The limit cannot be cheated.** An upload that has another size or type than announced is never shown as evidence, and its file is removed. This also holds when the client never reports back: the file is removed at the next upload in that project.
- **AC6 Progress and failure.** Each file shows its progress. If one of three fails, the other two are attached and the failed one offers "Try again". The recorded result is never affected.

### Opening

- **AC7 Look at it.** Sam opens the closed cycle and sees the screenshot large, with the previous and next one reachable by keyboard. Text and JSON files up to 1 MB show as plain text. Other files download.
- **AC8 Other projects.** Olga, who is not a member, gets `404` when she asks for the address of the file, and there is no address that works without asking. An address stops working after 5 minutes.
- **AC9 Expired.** For a file older than 60 days, the details stay and it shows "Expired on 27 February 2027", not a broken image or an error. The API answers `410` `evidence_expired`.

### Keeping and removing

- **AC10 Keep.** Leo chooses "Keep permanently" on a file. It shows "Kept permanently", and is still there after 60 days. Mia gets `403`.
- **AC11 Remove.** Mia removes a screenshot that she attached by mistake, after a confirmation that says it cannot be undone. The file is gone from storage, and the result shows "Removed by Mia Engineer". She cannot remove Leo's files, but Leo can remove hers. API tokens get `403`.
- **AC12 Closed cycles.** Nothing can be attached or removed in a closed or archived cycle (`409`). Keeping is still possible.

### Operation

- **AC13 Without storage.** If no storage is configured, everything else works. The runner says "Attaching files is not set up on this server".
- **AC14 Audit.** Attaching, keeping and removing write an audit row, without the file's address.
- **AC15 Expiry rule.** The setup guide for R2 has the exact 60-day rule for `evidences/ephemeral/`, none for `evidences/audit/`, the CORS setting for this app only, and a command that checks all three.

"Accept when" in `docs/slices.md` is covered by AC3 (direct), AC4 and AC5 (limits), AC8 (other project) and AC9 (expired).

## Rules

- **Size:** up to 10 MB for each file and 20 files for each result.
- **Types:** PNG, JPEG, WebP, GIF, MP4, WebM, plain text (`.txt`, `.log`), JSON, ZIP and GZIP. HTML and SVG are refused, because they can run scripts when opened.
- **Smaller screenshots:** the browser turns PNG and JPEG screenshots into WebP when that makes them smaller and the browser can do it. Otherwise the original is sent.
- **Expiry:** 60 days after the upload, fixed. The date in our database decides what is shown. R2 may remove the file somewhat later.
- **Recording again** keeps the files, because they document what was seen before. Each shows when it was added. Files can also be added before there is a result.
- Attaching never raises the `revision` of a result, so it never gets in the way of someone recording it.
- **Names** are shown as plain text. The path in storage uses only our own ids and the file's ending.

## How an upload works

1. The client asks the API for permission, with name, type and size. The API checks role, cycle and limits, and stores a `pending` row.
2. The API returns an address for one `PUT`, valid for 10 minutes and tied to that type. Cloudflare's documentation promises this for the type, but does not mention the size. The builder tries whether R2 refuses another size too. Step 4 checks it in any case.
3. The client sends the file to R2.
4. The client reports back. The API asks R2 for the real size and type. If they match, the row becomes `ready`. If not, the file is removed.

Pending uploads count toward the limit of 20 for 10 minutes and are never shown. A file that is not reported within that time is removed when someone next asks to upload in the project, so it cannot fill the storage unseen.

## Data model

Migration `s09`.

**`evidences`**: `id` (random UUID), `project_id`, `execution_id`, `file_name`, `content_type`, `size_bytes`, `object_key`, `retention` (`ephemeral`, `audit`), `status` (`pending`, `ready`, `removed`), `uploaded_by_ref`, `created_at`, `expires_at`, `removed_by_ref`, `removed_at`. The foreign key to the execution includes the project.

Path in storage: `evidences/ephemeral/{project_slug}/{execution_id}/{id}.webp`. "Keep permanently" has R2 copy the file to `evidences/audit/...`, so it never passes through the API.

Settings: `R2_ENDPOINT_URL`, `R2_BUCKET`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`. New backend dependency: `boto3`, as the guide says.

## API

Under `/api/v1/projects/{project_id}`.

| Request | Lowest role | Success |
|---|---|---|
| `POST /executions/{id}/evidence` `{file_name, content_type, size_bytes}` | qa_engineer | `201` `{id, upload_url, headers, expires_in}` |
| `POST /evidence/{id}/complete` | the one who asked | `200` evidence. Repeating it changes nothing. |
| `GET /executions/{id}/evidence` | viewer | `200` list, with `state`: `available`, `expired` or `removed` |
| `GET /evidence/{id}/url` | viewer | `200` `{url, expires_in}` |
| `POST /evidence/{id}/keep` | qa_lead | `200` evidence |
| `DELETE /evidence/{id}` | qa_engineer for own files, qa_lead for all, signed-in users only | `204` |

| Status | Code | When |
|---|---|---|
| `409` | `conflict` | The cycle is closed, or there are already 20 files |
| `409` | `upload_mismatch` | The stored file has another size or type, or is not there |
| `410` | `evidence_expired`, `evidence_removed` | The file no longer exists |
| `422` | `validation_error` | Type not allowed, or too large |
| `503` | `evidence_unavailable` | Storage is not configured or does not answer |

Except for images and video, addresses make the browser download the file instead of opening it.

There are no MCP tools for evidence. The guide lists none.

## Screens

| Screen | What changes |
|---|---|
| Runner | "Attach files", a drop area, paste, shortcut `A`, and the list of files with previews |
| Cycle | The number of files for each result |
| Preview dialog | Image, video or text, with previous, next, download, "Keep permanently" and "Remove" for those who may |

| Part | Empty | Loading | Error |
|---|---|---|---|
| Files of a result | "No files", with the limits for those who may attach | Progress for each file | AC6 |
| Preview | n/a | "Loading the file" | "The file cannot be loaded. Try again." This asks for a new address. |

Leaving the page during an upload asks first.

## Infrastructure

- `infra/r2.md`: how to create the bucket and a key that can reach only this bucket, with the lifecycle and CORS rules as files. CORS allows `PUT` and `GET` from this app only. Signed addresses work only on Cloudflare's own storage domain, not on a custom one.
- For development and tests, a local container with S3-compatible storage in `compose.yaml`, and its settings in `.env.example`. Worktrees and tests that run side by side share the container but not the bucket. Both CI files start it too.
- **You create the R2 bucket and its key yourself** and enter them in Render. I will not create accounts or handle these secrets. Turning on R2 needs a checkout in Cloudflare, also for the free amount. Its documentation does not say whether that asks for a payment card.

## Also changes

- `ROLE_ABILITIES`, and sample data: two small images and a log on sample results when local storage is running.
- `clear` also empties the local storage, and refuses any storage that is not on this machine.

## Out of scope

- Upload from tests (S10), and Playwright reports opened inside the TMS.
- Files on cases or on single steps, and drawing on screenshots.
- A setting for the number of days, and virus scanning.
- Showing how much storage is used.

## Open questions

1. **Is a fixed 60 days right?** Suggested: yes, and `evidence_ttl_days` is dropped from the guide until someone needs it. A setting would promise something the R2 rule does not do.
2. **Are 10 MB for a file and 20 files right?** Suggested: yes. R2 has 10 GB free (checked on 2026-12-31), which 1,000 files of the largest size would fill. Beyond that, Cloudflare charges for storage.
3. **May a tester remove evidence?** Suggested: only their own, while the cycle is open. A screenshot can show a password, so removing must be possible.
4. **What uses the permanent `evidences/audit/` area?** The guide names it without saying how files get there. Suggested: the "Keep permanently" button for leads.
5. **Is a storage container for local development fine?** Suggested: yes. It is free and only runs on your machine. The builder picks a maintained one and tells you which. The real R2 bucket is tried once before the first deployment.

## Answers

The user approved the spec on 2026-12-31 and accepted all five suggestions:

1. Evidence expires after a fixed 60 days, and `evidence_ttl_days` is dropped.
2. Up to 10 MB for each file and 20 files for each result.
3. Testers remove only their own files, while the cycle is open. Leads and admins can remove any.
4. `evidences/audit/` holds what a lead chooses to "Keep permanently".
5. Local development and tests use a free storage container. The real R2 bucket is tried once before the first deployment.
