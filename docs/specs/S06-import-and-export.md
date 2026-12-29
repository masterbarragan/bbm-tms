# S06 Import and export

Status: waiting for approval (Gate 1). Written on 2026-12-29, before S02 and S03 were built. `/build` checks it against the finished slices first.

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
- **AC10 Too big.** A file over 5 MB gives `413`, and the wizard says so before sending it. A file with more than 5,000 cases gives `422`.
- **AC11 Real files.** Files in UTF-8 with or without a byte order mark, and in Windows-1252, separated by commas, semicolons or tabs, show accents such as "contraseña" correctly in the preview.

### Export

- **AC12 Export what you see.** Sam exports the list filtered by the tag `smoke`. The file has exactly the cases of the filtered list. A viewer can export.
- **AC13 There and back.** A CSV or JSON export of the sample project, imported again, previews as all unchanged. This includes line breaks, quotes, accents, tags, text such as `=1+1` and `'=1+1`, and cases with shared steps, which keep their link.
- **AC14 No formulas.** A title `=HYPERLINK("http://x")` is exported to CSV as text, so a spreadsheet program shows it and does not run it. The same goes for cells that start with `+`, `-`, `@`, a tab or a carriage return.

### Access

- **AC15 Roles, isolation, audit.** Mia and Sam get `403` for preview and import. Someone outside the project gets `404` for all routes. A key from another project is never matched. Each case that is created or changed writes an audit row, and so does the import itself.

"Accept when" in `docs/slices.md` is covered by AC1, AC5, AC7, AC10, AC13 and AC14.

## Rules

- **What counts as one case with one row per step:** a row with a key or a title starts a case. The rows below with the same key, or with both cells empty, add steps to it.
- **Errors on a row:** a field that breaks an S02 or S03 rule, a key used twice in the file, or a key of an archived case ("Restore it first").
- **Shared steps:** the file holds the full text. If it equals the case's current steps, the link stays. If not, the steps are replaced by normal ones, and the preview warns that the case loses its link.
- **Leaving out the leading `'`:** export adds a `'` before a risky cell. Import removes it only from files with the exact headers of a TMS export.

## Data model

Migration `s06`.

**`import_jobs`**: `id`, `project_id`, `idempotency_key`, `request_hash`, `file_name`, `format`, `size_bytes`, `created_count`, `updated_count`, `unchanged_count`, `error_count`, `result_json` (what a repeated request gets back), `created_by_ref`, `created_at`. Unique `(project_id, idempotency_key)`. The file itself is not stored. Previews are not stored.

## API

Under `/api/v1/projects/{project_id}/test-cases`.

| Request | Lowest role | Success |
|---|---|---|
| `POST /import/preview` | qa_lead | `200` columns, suggested or used mapping, unknown values, counts, outcome by case, warnings, `preview_hash` |
| `POST /import` with `Idempotency-Key` | qa_lead | `200` counts and the skipped rows |
| `GET /export?format=csv` or `json`, and the S03 search parameters without paging | viewer | `200` file to download |

Both import requests send:

```json
{
  "file_name": "zephyr.csv",
  "format": "csv",
  "content": "Key,Name,Priority\nSHOP-T1,Pay,Blocker\n",
  "mapping": {
    "columns": {"Key": "key", "Name": "title", "Priority": "priority"},
    "values": {"priority": {"Blocker": "critical"}},
    "key_prefix": ""
  }
}
```

A preview may leave out `mapping`. `POST /import` also needs the `preview_hash`, and `skip_errors: true` if there are errors. The hash covers the content, the mapping and the planned outcome, so the server compares its new plan with the promised one without storing previews.

| Status | Code | When |
|---|---|---|
| `409` | `preview_outdated` | The outcome would differ from the preview |
| `409` | `idempotency_key_reused` | The same key was used for another request |
| `409` | `conflict` | There are errors and `skip_errors` is false |
| `413` | `payload_too_large` | Over 5 MB |
| `422` | `validation_error` | Not readable as CSV or JSON, too many cases, no title column, or no `Idempotency-Key` |

Export formats:

- **CSV:** UTF-8 with a byte order mark, one row per step, with the columns `key`, `title`, `preconditions`, `priority`, `kind`, `status`, `tags`, `step`, `action`, `data`, `expected`. Case fields are only in the first row of each case, and the key is in every row.
- **JSON:** `{"format": "bbm-tms-cases", "version": 1, "cases": [...]}`.

There are no MCP tools for import and export. The guide lists none.

## Screens

| Screen | Address | What it shows |
|---|---|---|
| Import wizard | `cases/import` | Four steps: choose a file, map columns and values, preview, result. Going back keeps the choices. |
| Cases list | `cases` | "Import" for leads and admins, and "Export" with CSV or JSON for the current filters |

| Part | Empty | Loading | Error |
|---|---|---|---|
| File | Explains the formats and the limit, with a sample file to download | "Reading the file" | "This file cannot be read as CSV" with the row, if known |
| Preview | "The file has no cases" | "Checking 120 cases". Nothing can be applied yet. | "Try again", with the mapping kept |
| Apply | n/a | "Importing". The button cannot be used twice. | After a lost connection, "Try again" uses the same `Idempotency-Key`, so it is safe |
| Export | "No cases match" and no download | "Preparing the export" | "Try again" |

The preview can be filtered by outcome. Leaving the wizard before applying asks first.

## Also changes

- `ROLE_ABILITIES`, and the rule in `CLAUDE.md` that one body limit covers all routes: the two import routes get `MAX_IMPORT_BYTES`, 5 MB by default.
- Example files in the tests for both step layouts.

## Out of scope

- Connecting to the Zephyr or Qase API, and importing their folders, attachments, runs or history.
- Excel files. Save them as CSV first.
- Saved mappings, undoing an import, and a page with past imports.
- Exporting old versions, reviews or audit data.
- Archiving cases that are missing from the file.

## Open questions

1. **Can you give me a real export file from Zephyr and from Qase?** Suggested: yes, with a few cases and nothing confidential. Their layouts differ by version and settings, so I have not described them from memory. Without a file, only the general layouts in AC4 are tested.
2. **Who can import?** Suggested: QA leads and admins, because one file can change hundreds of cases.
3. **What happens to rows with errors?** Suggested: they are skipped after an explicit tick. The alternative refuses the file until every row is right.
4. **Is 5 MB the right limit?** Suggested: yes. The current 1 MB for all requests may be too small for 2,000 cases, and Render's free plan has little memory.
