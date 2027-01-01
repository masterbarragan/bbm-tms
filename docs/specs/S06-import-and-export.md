# S06 Import and export

Status: approved by the user on 2026-12-31, with the answers under "Answers". Written on 2026-12-29. Checked on 2026-12-31 against the finished S01 to S05. `/build` checks it again against the slices it needs.

## Who it is for

- **QA leads and admins** bring in cases from Zephyr, Qase or a spreadsheet, and see what will happen before anything changes.
- **Everyone in the project, viewers included,** exports cases to CSV or JSON.

Afterwards a team can move its existing cases to the TMS and stop using the old tool for them.

## Acceptance criteria

The examples use "Web shop" with Leo (QA lead), Mia (QA engineer) and Sam (viewer).

### Import

- **AC1 Preview.** Leo chooses a CSV file with 120 cases. The preview says "100 new, 15 changed, 3 unchanged, 2 with errors" and lists each case with its row number, key, outcome and, for errors, the reason. No case, tag or version was written.
- **AC2 Columns.** The wizard suggests which column goes to which field from the headers, and Leo can change it. The preview follows his choice. A file without a column for the title cannot continue.
- **AC3 Other words for values.** The file has the priority "Blocker", which the TMS does not know. The wizard lists it and Leo maps it to `critical`. A value without a mapping is an error on its rows.
- **AC4 Steps.** Both common layouts work: one row per step, and one row per case with numbered steps inside one cell. The order of the steps is kept.
- **AC5 Apply what was promised.** Applying gives exactly the counts of the preview. If a case changed in between so that the outcome would differ, the answer is `409` `preview_outdated`, nothing is written, and the wizard shows a new preview.
- **AC6 Errors.** Rows with errors are skipped only after Leo ticks "Import the other 118 cases". Everything else is imported in one transaction: if it fails halfway, nothing is imported.
- **AC7 Once only.** Sending the same request twice with the same `Idempotency-Key`, also at the same moment, imports once, and both get the same result. The same key with other content gives `409`.
- **AC8 Keys.** A case whose key exists is updated, and gets a new version only if its title, preconditions or steps differ. An unknown key creates a case with that key. No key creates a case with an automatic one, and the preview warns that importing the file again would create it again. With the prefix `SHOP-`, the plain id `12` becomes `SHOP-12`.
- **AC9 Fields left out.** A field without a column keeps its value in cases that exist. An empty cell in a mapped column clears the value, or gives the default for priority, kind and status.
- **AC10 Too big.** A file over 5 MB gives `413`, and the wizard says so before sending it. A file just under 5 MB with many quotes and line breaks is accepted. A file with more than 5,000 cases or 50,000 steps gives `422`.
- **AC11 Real files.** Files in UTF-8 with or without a byte order mark, and in Windows-1252, separated by commas, semicolons or tabs, show accents such as "contraseña" correctly in the preview.

### Export

- **AC12 Export what you see.** Sam exports the list filtered by the tag `smoke`. The file has exactly the cases of the filtered list. A viewer can export.
- **AC13 There and back.** A CSV or JSON export of the sample project, imported again, previews as all unchanged. This includes line breaks, quotes, accents, tags, text such as `=1+1` and `'=1+1`, and cases with shared steps, which keep their link.
- **AC14 No formulas.** A title `=HYPERLINK("http://x")` is exported to CSV as text, so a spreadsheet program shows it and does not run it. The same goes for cells that start with `+`, `-`, `@`, a tab or a carriage return.

### Access

- **AC15 Roles, isolation, audit.** Mia and Sam get `403` for preview and import. Someone outside the project gets `404` for all routes. A key from another project is never matched. Each case that is created or changed writes an audit row, and so does the import itself.

### Side effects and speed

- **AC16 Approvals.** If the file changes the title, preconditions or steps of approved cases, the preview says so, such as "4 approved cases will need a new review", and marks them. After applying they are "Not approved", as after any edit.
- **AC17 Speed.** Importing 2,000 new cases with 5 steps each takes under 20 seconds locally, and the number of database statements does not grow with the number of cases.

### Qase

- **AC18 A Qase export.** The wizard recognises a Qase export by its headers and suggests the whole mapping under "Qase layout". With the prefix `SHOP-` filled in, the user's own export of 499 cases previews as 499 new and 0 errors, with all 3,120 steps in order, and quotes, slashes and accents as they look in Qase. Its 84 suite rows are named as such and are not errors.
- **AC19 Nothing is lost silently.** Before applying, the wizard lists every column with content that will not be imported, with the number of cases that use it.

"Accept when" in `docs/slices.md` is covered by AC1, AC5, AC7, AC10, AC13 and AC14.

## Rules

- **What counts as one case with one row per step:** a row with a key or a title starts a case. The rows below with the same key, or with both cells empty, add steps to it.
- **Rows that are not cases:** a row without key, title and steps is skipped and counted, not added to the case above it.
- **Errors on a row:** a field that breaks an S02 or S03 rule, a key used twice in the file, or a key of an archived case ("Restore it first").
- **Writing many cases:** the import holds the project lock until it is done, so other changes to cases and tags in that project wait. Saving case by case, as the editor does, takes several statements for each and would make them wait too long. The import therefore writes in bulk, as editing a shared step does, and follows the same rules for versions, approvals, search text and `revision`.
- **Keys of deleted cases** can be used again, as when typing one. Automatic keys still pass them over.
- **Shared steps:** the file holds the full text. If it equals the case's current steps, the link stays. If not, the steps are replaced by normal ones, and the preview warns that the case loses its link.
- **The protecting `'`:** export adds a `'` wherever a spreadsheet program could start a cell with a risky sign. That is the start of a text, and the place after each comma, semicolon, tab or line break inside it, because the program may separate with another sign than the file. Import removes exactly one `'` from each of these places, and only in files with the exact headers of a TMS export. The sample file has the same headers with capitals, because people fill it in by hand and nothing may be removed from it.

## Qase layout

Taken from a real export of 2026-12-31. It has one row for each case, UTF-8 without a byte order mark, commas, and 26 columns that start with `v2.id`. Rows for suites come among them: `v2.id` and `title` are empty and `suite_without_cases` is `1`. They may have fewer columns than the header.

Steps are in three cells, `steps_actions`, `steps_result` and `steps_data`. Each has one numbered line for each step, with the text in quotes and escaped as in JSON:

```text
1. "Open `\/cart` and press \"Pay\"."
2. "Enter the card number."
```

The numbers join the three cells. If they do not match, the row is an error.

| Qase | TMS |
|---|---|
| `v2.id`, a plain number | key, with the prefix. The prefix is suggested from a file name such as `SHOP-2026-12-31.csv`. |
| `title`, `tags`, `priority` | the same field |
| `description`, `preconditions`, `postconditions` | preconditions, see question 5. A cell with only `None` counts as empty. |
| `automation` | kind: `automated` is `automated`, `is-not-automated` is `manual` |
| `status` | status: `actual` is `active` |
| `suite`, `suite_id`, `suite_parent_id` | a tag with the path, see question 6 |
| `severity`, `type`, `behavior`, `layer` | nothing, or tags, see question 7 |
| `is_flaky`, `is_muted`, `milestone`, `parameters`, `steps_type` | nothing. AC19 lists them when they have content other than `no` or `classic`. |

Values that the real file does not have, such as other states or Gherkin steps, are not guessed. Unknown values go through AC3, and a case with another `steps_type` than `classic` is an error on its row.

## Data model

Migration `s06`.

**`import_jobs`**: `id`, `project_id`, `idempotency_key`, `request_hash`, `file_name`, `format`, `size_bytes`, `created_count`, `updated_count`, `unchanged_count`, `error_count`, `result_json` (what a repeated request gets back), `created_by_ref`, `created_at`. Unique `(project_id, idempotency_key)`. The file itself is not stored. Previews are not stored.

## API

Under `/api/v1/projects/{project_id}/test-cases`.

| Request | Lowest role | Success |
|---|---|---|
| `POST /import/preview` | qa_lead | `200` columns, suggested or used mapping, unknown values, counts, outcome by case, warnings, `preview_hash` |
| `POST /import` with `Idempotency-Key` | qa_lead | `200` counts and the skipped rows |
| `GET /export?format=csv` or `json`, `separator=comma` (default) or `semicolon` for CSV, and the S03 search parameters without paging | viewer | `200` file to download |

Both import requests send:

```json
{
  "file_name": "zephyr.csv",
  "format": "csv",
  "content": "Key,Name,Priority\nSHOP-T1,Pay,Blocker\n",
  "mapping": {
    "columns": {"Key": "key", "Name": "title", "Priority": "priority", "Area": "tag"},
    "values": {"priority": {"Blocker": "critical"}},
    "key_prefix": ""
  }
}
```

Several columns may go to `preconditions`. Each part then starts with the name of its column. A column that goes to `tag` adds a tag such as `area: checkout`.

A preview may leave out `mapping`. `POST /import` also needs the `preview_hash`, and `skip_errors: true` if there are errors. The hash covers the content, the mapping and the planned outcome, so the server compares its new plan with the promised one without storing previews.

| Status | Code | When |
|---|---|---|
| `409` | `preview_outdated` | The outcome would differ from the preview |
| `409` | `idempotency_key_reused` | The same key was used for another request |
| `409` | `conflict` | There are errors and `skip_errors` is false |
| `413` | `payload_too_large` | Over 5 MB |
| `422` | `validation_error` | Not readable as CSV or JSON, too many cases or steps, no title column, or no `Idempotency-Key` |

Export formats:

- **CSV:** UTF-8 with a byte order mark, separated by commas or semicolons, one row per step, with the columns `key`, `title`, `preconditions`, `priority`, `kind`, `status`, `tags`, `step`, `action`, `data`, `expected`. Case fields are only in the first row of each case, and the key is in every row.
- **JSON:** `{"format": "bbm-tms-cases", "version": 1, "cases": [...]}`.

There are no MCP tools for import and export. The guide lists none.

## Screens

| Screen | Address | What it shows |
|---|---|---|
| Import wizard | `cases/import` | Four steps: choose a file, map columns and values, preview, result. Going back keeps the choices. |
| Cases list | `cases` | "Import" for leads and admins, and "Export" with CSV or JSON for the current filters. For CSV and for the sample file you choose what your spreadsheet program separates columns with. The language of the browser decides what is chosen at first. |

| Part | Empty | Loading | Error |
|---|---|---|---|
| File | Explains the formats and the limit, with a sample file to download | "Reading the file" | "This file cannot be read as CSV" with the row, if known |
| Preview | "The file has no cases" | "Checking 120 cases". Nothing can be applied yet. | "Try again", with the mapping kept |
| Apply | n/a | "Importing". The button cannot be used twice. | After a lost connection, "Try again" uses the same `Idempotency-Key`, so it is safe |
| Export | "No cases match" and no download | "Preparing the export" | "Try again" |

The preview can be filtered by outcome. Leaving the wizard before applying asks first.

## Also changes

- `ROLE_ABILITIES`, and the rule in `CLAUDE.md` that one body limit covers all routes: the two import routes get `MAX_IMPORT_BYTES`, 5 MB by default, for the file. The request around it may have twice that size, because JSON writes quotes and line breaks with an extra character.
- Example files in the tests for both step layouts and for Qase, with invented content. The user's own export is used only on this machine and never committed, because the repository is public.

## Out of scope

- Connecting to the Zephyr or Qase API, and importing their attachments, runs or history. Folders become tags at most (question 6).
- Excel files. Save them as CSV first.
- Saved mappings, undoing an import, and a page with past imports.
- Exporting old versions, reviews or audit data.
- Archiving cases that are missing from the file.

## Open questions

1. **Can you give me a real export file from Zephyr and from Qase?** Suggested: yes, with a few cases and nothing confidential. Their layouts differ by version and settings, so I have not described them from memory. Without a file, only the general layouts in AC4 are tested.
2. **Who can import?** Suggested: QA leads and admins, because one file can change hundreds of cases.
3. **What happens to rows with errors?** Suggested: they are skipped after an explicit tick. The alternative refuses the file until every row is right.
4. **Is 5 MB the right limit?** Suggested: yes. The current 1 MB for all requests may be too small for 2,000 cases, and Render's free plan has little memory.
5. **Where do Qase's description and postconditions go?** The TMS has no such fields. In the real file, all 499 cases have a description and 292 have postconditions. Suggested: join them with the preconditions, each part under its own heading. The longest result has 1,366 of 5,000 characters. The alternative adds two real fields to test cases, which also changes the editor, versions, search, comparison and MCP, and should be a slice of its own.
6. **Should Qase suites become tags?** Suggested: yes, one tag with the path, such as `suite: ui/test_cart.py`, with a tick to turn it off. Otherwise the grouping is lost. In S07 a dynamic suite can then use the tag. The real file gives 81 such tags.
7. **What about severity, type, behavior and layer?** Suggested: not imported unless chosen in the wizard, where each can become a tag such as `type: security`. AC19 shows what is left out.

## Answers

The user, on 2026-12-31:

1. There is no Zephyr export. The user gave a real one from Qase, described under "Qase layout". For Zephyr only the general layouts in AC4 are tested.
2. QA leads and admins can import.
3. Rows with errors are skipped after an explicit tick.
4. The limit is 5 MB.
5. Description and postconditions are joined with the preconditions, each part under its own heading.
6. Qase suites become tags with their path, with a tick to turn it off.
7. Severity, type, behavior and layer are not imported unless chosen in the wizard, where each can become a tag.

On 2027-01-01, during the build:

8. Suite paths that cannot be a tag are shortened instead of being an error. The end of the path is kept, such as `suite: …/saved card`, and commas are replaced. The preview shows each change, and two different suites never get the same tag.

## Feedback

**2027-01-01, the user, after the code review and `docs/uat/runs/S06-run-03.md`:** "Fix them"

It answers the suggestion to fix these three before acceptance. The first two are bugs, the third is a new limit:

1. **P6.** On a computer where the spreadsheet program separates cells with `;`, such as Windows in Spanish (Colombia), the exported CSV and the sample file open in one column. They must open with one column for each field, with accents and line breaks intact. A file edited and saved there must come back in correctly.
2. **P7.** In the same situation, text inside a cell, such as `Result;=SUM(40+2)`, runs as a formula. AC14 then holds for every CSV the TMS offers, whether the spreadsheet program separates with commas or with semicolons. AC13 still holds.
3. **Memory.** A file of 1.4 MB with 5,000 cases of 100 steps used more than 600 MB, and the host has 512 MB. A file with more than 50,000 steps in total gives `422`, and the wizard says the limit and the number found. AC17 and the real Qase file stay far below it.

After `docs/uat/runs/S06-run-04.md`, the field for the separator (P10) and the field for the file (P8) were made to fit a window of 375 px. This was measured in the browser, and case 23 was not run again.

The other findings are in `docs/specs/pending-fixes.md`.
