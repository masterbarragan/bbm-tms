# UAT test cases: S06 Import and export

These cases follow whole tasks through the screens, as the people who will use the TMS. They were written on 2027-01-01 from `docs/specs/S06-import-and-export.md` and `docs/slices.md`, before the app was opened. Results are recorded in `docs/uat/runs/`.

Steps say what the person wants to do, not which button to press. If a tester cannot find the way from the screen alone, that is a finding.

A **UAT case** is a test in this document. A **test case** is what the people in it bring into the TMS.

## Before you start

- Use a separate, empty database and your own copy of the app on localhost. `CLAUDE.md` has the commands for a second copy, under "In a worktree". Create the superadmin with the command there, then run `seed`. It makes the sample projects, such as `web-shop`, so the projects below have other short names.
- Create the people, projects and test cases below before UAT case 01, with requests or a script.
- Save each file under "Files" with a text editor, as UTF-8. Keep them outside the repo.
- Run the cases in order, unless a case says that it stands alone.
- Use a private window or a separate browser for each person who is signed in at the same time.
- Windows are 1280 x 800, unless a case says otherwise. "In sight" means inside the window without scrolling.
- Never write a password or token in these documents, and never use content from a real project.

Some steps cannot be done on a screen. They are marked:

| Mark | Meaning |
|---|---|
| **[Request]** | Send a request to the API, the way a script would |
| **[Database]** | Look in the test database with a database client |

| **[Spreadsheet]** | Open the file with a double click in a real spreadsheet program, such as Google Sheets, LibreOffice or Excel. Any program is fine. If you have none, mark the step as simulated or not run, never as seen. |

All other steps are done on the screen, with a mouse or keyboard.

Programs separate columns with a comma or with a semicolon, which depends on the language and region of the computer. Where a case says "your separator", it means the one of your program. Use a browser in Spanish (Colombia), unless the case says otherwise.

### People

Choose a different password of at least 12 characters for each person.

| Person | Email | All projects but Mobile | Mobile |
|---|---|---|---|
| Ana Ruiz | ana.ruiz@example.com | Admin | none |
| Leo Park | leo.park@example.com | QA lead | none |
| Mia Stone | mia.stone@example.com | QA engineer | none |
| Sam Reed | sam.reed@example.com | Viewer | none |
| Otto Berg | otto.berg@example.com | none | Admin |

### Projects

| Project | Short name | Content |
|---|---|---|
| Shop | `uat-shop` | The test cases below |
| Empty Shop, Move Shop, Limit Shop, Word Shop | `uat-empty`, `uat-move`, `uat-limit`, `uat-word` | Nothing |
| Dup A, Dup B, Dup C | `uat-dupa`, `uat-dupb`, `uat-dupc` | Nothing |
| Qase Shop, Qase Two | `uat-qase`, `uat-qase2` | Nothing |
| Phone Shop | `uat-phone` | Nothing |
| Mobile | `uat-mobile` | `CART-1` "A secret of the mobile team" |

Test cases in Shop, written by Mia:

| Key | Title | Content and state |
|---|---|---|
| `CART-1` | Add an article to the cart | Approved by Leo. Precondition `The shop is open`. Priority high, status active, kind manual, tag `smoke`. Steps `Open the page of an article`, `Press "Add to cart"` with the expected result `The cart opens`. |
| `CART-2` | Remove an article | Approved by Leo. Precondition `The cart has an article`. Priority medium, status active, tag `smoke`. Step `Press the bin`, expected `The cart is empty`. |
| `CART-3` | Change the number of articles | Never reviewed. Priority low, no tag. Step `Enter 3`, expected `The total changes`. |
| `LOG-1` | See old orders | Starts with the shared step "Sign in as a customer" (`Open the shop`, `Enter the email and password`), then `Open "My orders"`. Tag `login`. |
| `OLD-1` | Print a coupon | Archived. Step `Press Print`. |
| `TXT-1` | `=1+1` | Precondition with two lines, `"Quoted"; with semicolon` and `'=1+1 and contraseña`. Tag `smoke`. Step action `-5 articles`, test data `@home`, expected `+1 article`. |
| `TXT-2` | `=HYPERLINK("http://x.example","Click")` | No tag. Step `'=1+1`. |
| `TXT-3` | `a,=1+1` | No tag. Precondition with three lines, `Prices:`, `- low` and `- high`. Step `Look`, expected `Result;=SUM(40+2)`. |
| `TXT-4` | `Say '+','-' and '@'` | No tag. Precondition `Try '+', '-' and '@'`. Step `Enter a;'=2+2`, test data `b,'=3+3`. |

## Files

`team-cases.csv`, the spreadsheet of a team:

```csv
Key,Name,Preconditions,Priority,Labels,Owner,Action,Expected result
CART-1,Add an article to the cart,The shop is open,high,smoke,Kim,Open the page of an article,
CART-1,,,,,,"Press ""Add to cart""",The cart shows 1 article
CART-2,Remove an article,The cart has an article,medium,smoke,Kim,Press the bin,The cart is empty
CART-3,Change the number of articles,,high,,,Enter 3,The total changes
NEW-1,Cambiar la contraseña,Una cuenta,medium,"login, smoke",Kim,Abrir el perfil,Se ve el perfil
NEW-1,,,,,,Escribir la nueva contraseña,El botón se activa
NEW-1,,,,,,Guardar,La contraseña cambió
NEW-2,Pay by card,,Blocker,smoke,Joe,Press Pay,The order is confirmed
,Pay with a gift card,,low,,,Enter the code,The total is lower
OLD-1,Print a coupon,,low,,,Press Print,It is printed
NEW-3,,,low,,Joe,Press Help,The help opens
,,,,,Ask Kim about the rest,,
```

It has 8 test cases and one note. Once `Blocker` is mapped: 3 new (`NEW-1`, `NEW-2`, the one without a key), 2 changed (`CART-1`, `CART-3`), 1 unchanged (`CART-2`), 2 with errors (`OLD-1` is archived, `NEW-3` has no title).

`team-cases-fixed.csv`: the same, with the title `Open the help` for `NEW-3`, and without the lines of `OLD-1` and the gift card.

`mistakes.csv`:

```csv
Key,Title,Status,Kind,Tags,Action
DUP-1,First with this key,active,manual,,Do it
GOOD-1,A good one,active,manual,ok,Do it
DUP-1,Second with this key,active,manual,,Do it
bad key,A key with a space,active,manual,,Do it
LONG-1,<the letter x 201 times>,active,manual,,Do it
WORD-1,Unknown words,Someday,robot,,Do it
TAG-1,A tag that is too long,active,manual,<the letter y 51 times>,Do it
```

`cells.csv`, with all steps in one cell:

```csv
ID;Title;Steps;Expected Results
12;Cancel an order;"1. Open ""My orders""
2. Choose the order
   of today
3. Press Cancel";"1. The list is shown
3. The order is gone"
13;Rate an article;Give 5 stars;The stars are shown
```

`reordered.csv`, for fields that are left out or empty:

```csv
Key,Title,Priority,Tags
CART-2,Remove an article,,
```

`zephyr-like.csv`, with names of columns as another tool may have them:

```csv
Key,Name,Status,Objective,Folder,Test Script (Step-by-Step) - Step,Test Script (Step-by-Step) - Test Data,Test Script (Step-by-Step) - Expected Result
ZED-T1,Search for shoes,Approved,Find articles fast,/search,Type shoes,shoes,Shoes are shown
,,,,,Press Enter,,The list opens
ZED-T2,Empty search,Draft,,/search,Press Enter,,A hint is shown
```

`link.csv`: `LOG-1` with its three steps as they are, one per row. `link-changed.csv`: the same, with `Open the new shop` as the first step.

`SHOP-2027-01-01.csv`, a file in the "Qase layout" of the spec: all 26 columns, 6 test cases and 3 rows for suites, all invented. The columns are in the order of the table in the spec. It has:

- ids 1 to 6, and these suite paths: `ui` / `Cart` for 1 and 2, `ui` for 3, `Checkout, payment and everything else a customer does` / `Saved cards` / `Visa` for 4, `Checkout, payment and everything else a customer does` / `Saved cards` / `Mastercard` for 5, none for 6
- steps with quotes, `\/` and `contraseña`, and case 1 with three steps
- a description for all, `None` as precondition for 2, a postcondition for 3
- `automated` for 1 and `is-not-automated` for the others, `severity` major, `type` security for 1 and functional for the others
- `milestone` `Spring` for 1 and 2, `is_flaky` `yes` for 3

Others: `names.csv` (`Key,Title` with `contraseña`, `größe` and `façade`), in UTF-8 with a byte order mark, in UTF-8 without one, and in Windows-1252, once each with commas, semicolons and tabs. `photo.csv`, which is a PNG picture with another name. `empty.csv` with nothing in it. `headers.csv` with only `Key,Title`. `no-title.csv` with `Number,Comment` and a row. `quote.csv`, where a quote is opened in row 3 and never closed. `just-under.csv`, a little under 5 MB with many quotes and line breaks. `too-big.csv`, 1 byte over 5,242,880. `5001.csv` with 5,001 test cases. `50000-steps.csv` and `50001-steps.csv` with 5,000 test cases that have 50,000 and 50,001 steps together, one per row. `2000.csv` with 2,000 test cases of 5 steps each.

### Acceptance points

| Point | What | UAT cases |
|---|---|---|
| AC1 | Preview with counts, rows, outcomes, reasons, and nothing written | 02, 05 |
| AC2 | Columns suggested and changeable, no title cannot continue | 02, 04, 07, 25 |
| AC3 | Unknown words are mapped or become errors | 02, 05, 25 |
| AC4 | One row per step, or numbered steps in a cell | 02, 07 |
| AC5 | Applies what was promised, or shows a new preview | 03, 14 |
| AC6 | Errors skipped only after a tick | 03, 05 |
| AC7 | Once only | 15, 28 |
| AC8 | Keys, versions, no key, prefix | 02, 03, 06, 07 |
| AC9 | Fields left out or empty | 08 |
| AC10 | 5 MB, 5,000 test cases and 50,000 steps | 10 |
| AC11 | Accents and separators | 09 |
| AC12 | Export what you see | 17 |
| AC13 | There and back | 18, 19 |
| AC14 | No formulas, with both separators | 01, 20 |
| AC15 | Roles, isolation, audit | 21, 22 |
| AC16 | Approvals | 02, 03 |
| AC17 | 2,000 in under 20 seconds | 24 |
| AC18 | Qase | 11, 12 (the real file) |
| AC19 | Nothing lost silently | 02, 11, 13 |
| Answers | 6 and 7 in 13, 8 in 11 | |
| Shared steps | The link stays or is lost with a warning | 19 |
| Screens | Empty, loading, errors, leaving, phone, keyboard, sample file | 01, 04, 15, 16, 17, 23, 26 |
| S01 to S05 | Earlier slices still work | 27 |

**Left out, because a person cannot see them:** that one transaction holds the whole import (AC6), two identical requests at the same moment (AC7), the lock, and the number of statements (AC17). `slice-verifier` and the automated tests cover these.

---

## UAT-S06-01 A lead finds out how to bring cases in

**Role:** QA lead (Leo). **Priority:** high. **Covers:** screens.
**In place first:** the starting data. Signed in as Leo, on Empty Shop.

| # | Step | Expected result |
|---|---|---|
| 1 | Open the test cases of the empty project and look for a way to bring in many at once. | "Import" is in sight. |
| 2 | Open it and read, without choosing a file. | You learn which formats are accepted, the limit of 5 MB, that Excel files must be saved as CSV, and that nothing changes before you confirm. |
| 3 | Look at what you can choose for the sample file. | You are asked what your spreadsheet program separates columns with. With a browser in Spanish (Colombia), the semicolon is chosen already. You understand what to do if you do not know. |
| 4 | Get the sample file. | A file is downloaded, with the headers `Key`, `Title` and so on. |
| 5 | **[Spreadsheet]** Open it. | One column for each field, and a test case with several steps in several rows. |
| 6 | Choose the sample file and go on to the preview without changing anything. | Everything in it is new, with 0 errors. |
| 7 | Import it, then open one of the test cases. | The result tells the number. You find the test cases from there. The steps are in the order of the file. |
| 8 | Get the sample file again. In it, write a test case by hand: key `HAND-1`, title `'+' is a sign`, preconditions `Try '+', '-' and '@'`, action `Enter 1,'-2`, expected result `'=1+1`. Save it as CSV, and import it. | `HAND-1` is new. It has exactly the text that you wrote, with every `'`. |
| 9 | Open the page with a browser in English (United States). | The comma is chosen already. |

## UAT-S06-02 A lead checks a spreadsheet with mistakes before anything changes

**Role:** QA lead (Leo). **Priority:** high. **Covers:** AC1, AC2, AC3, AC4, AC8, AC16, AC19.
**In place first:** Shop with its starting data. Signed in as Leo.

| # | Step | Expected result |
|---|---|---|
| 1 | Choose `team-cases.csv` in the import. | The columns are shown with a suggestion for each: key, title, preconditions, priority, tags, action and expected result. `Owner` has none. |
| 2 | Look for what the TMS does not know. | `Blocker` is listed as an unknown priority. You can choose one of the four priorities for it. |
| 3 | Go to the preview without choosing one. | `NEW-2` is an error that names `Blocker`. |
| 4 | Go back, choose `critical` for `Blocker`, and open the preview again. | 3 new, 2 changed, 1 unchanged, 2 with errors. All other choices are kept. |
| 5 | Read the two errors. | `OLD-1` in row 11: it is archived, restore it first. `NEW-3` in row 12: it has no title. Rows are numbered as in a spreadsheet, with the headers in row 1. |
| 6 | Find out what you would lose. | `Owner` is listed as not imported, with the number of test cases that use it. The row with only a note is counted as skipped. |
| 7 | Find out what happens to approvals. | 1 approved case will need a new review, and it is `CART-1`. `CART-3` and `CART-2` are not marked. |
| 8 | Find out what happens if you import this file again later. | There is a warning about the case without a key: it would be created again. |
| 9 | Show only the errors, then only the changed ones. | The list follows. |
| 10 | Judge from the screen alone: What will be changed in `CART-1`? Are test cases that are not in the file touched? Can it be undone? | You can answer all three. The page says that test cases that are not in the file stay as they are, and that an import cannot be undone. For `CART-1` it says at least which fields change, and what is lost. |
| 11 | In another window, look at the list of test cases and at the tags. | No new test case and no new tag. `CART-1` is still version 1 and approved. |

## UAT-S06-03 A lead imports and gets what was promised

**Role:** QA lead (Leo). **Priority:** high. **Covers:** AC5, AC6, AC8, AC16.
**In place first:** case 02, in the preview.

| # | Step | Expected result |
|---|---|---|
| 1 | Try to import without agreeing to anything. | It is not possible. You see that you first have to tick that the other 6 cases are imported. |
| 2 | Tick it and import. | The result says 3 new, 2 changed, 1 unchanged, 2 skipped, as in the preview. |
| 3 | Find out which were skipped, so that you can correct them. | `OLD-1` and `NEW-3` are named with their rows and reasons. |
| 4 | Open `CART-1`. | Version 2. The second step expects `The cart shows 1 article`. "Not approved. Version 1 was approved." |
| 5 | Open `CART-3` and `CART-2`. | `CART-3` has the priority high and is still version 1. `CART-2` is version 1 and approved. |
| 6 | Open `NEW-1`. | `Cambiar la contraseña`, three steps in order with accents, the tags `login` and `smoke`. |
| 7 | Search for `contraseña` and for the gift card. | Both are found. The gift card has an automatic key. |

## UAT-S06-04 A lead chooses the wrong file and goes back

**Role:** QA lead (Leo). **Priority:** high. **Covers:** AC2, screens.
**In place first:** Move Shop. Stands alone.

| # | Step | Expected result |
|---|---|---|
| 1 | Choose `photo.csv`. | You are told that it cannot be read, in words a QA lead understands. You can choose another file. |
| 2 | Choose `empty.csv`, then `headers.csv`. | Each time you are told that there are no cases in the file. |
| 3 | Choose `quote.csv`. | You are told that it cannot be read as CSV, and near which row. |
| 4 | Choose `no-title.csv`. | You see that a column for the title is needed, and cannot go on. After choosing `Comment` as the title you can. |
| 5 | Go back and choose `cells.csv` instead. | The columns and choices of the new file are shown, nothing is left of the old one. |
| 6 | Change the column `Expected Results` to "not imported", go to the preview, and go back to the columns. | The choice is still there. |
| 7 | Go back to the file, then forward again without choosing another. | The file and the choices are still there. |

## UAT-S06-05 A file full of mistakes

**Role:** QA lead (Leo). **Priority:** high. **Covers:** AC1, AC3, AC6.
**In place first:** Move Shop. Stands alone.

| # | Step | Expected result |
|---|---|---|
| 1 | Open the preview of `mistakes.csv`. Leave `Someday` and `robot` as they are. | `GOOD-1` is new. Errors name the row and the reason for: the key `DUP-1` used twice, the key `bad key`, the title over 200 characters, the word `Someday`, the word `robot`, and the tag over 50 characters. |
| 2 | Read each reason as someone who will correct the spreadsheet. | You know which cell to change, and how. |
| 3 | Import the others. | Only what was announced is there. |

## UAT-S06-06 A lead corrects the file and imports it again

**Role:** QA lead (Leo). **Priority:** high. **Covers:** AC8.
**In place first:** case 03. On Shop.

| # | Step | Expected result |
|---|---|---|
| 1 | From the result of case 03, start another import and choose `team-cases-fixed.csv`. Map `Blocker` again. | 1 new (`NEW-3`), 0 changed, 5 unchanged, 0 errors. |
| 2 | Import it. | It needs no tick. The result is as promised. |
| 3 | Choose the same file again. | 6 unchanged. It is clear that there is nothing to import. |
| 4 | Open `CART-1`. | Still version 2. |

## UAT-S06-07 Steps in one cell, and numbers as keys

**Role:** QA lead (Leo). **Priority:** high. **Covers:** AC2, AC4, AC8.
**In place first:** Move Shop. Stands alone.

| # | Step | Expected result |
|---|---|---|
| 1 | Choose `cells.csv`. | The separator `;` is recognised. ID, title, steps and expected result are suggested. |
| 2 | Open the preview without a prefix. | The keys `12` and `13` are refused, and you learn that a prefix solves it. |
| 3 | Fill in the prefix `SHOP-`, and open the preview. | `SHOP-12` and `SHOP-13` are new. |
| 4 | Import, and open `SHOP-12`. | Three steps: `Open "My orders"` with `The list is shown`, `Choose the order of today` on two lines without an expected result, and `Press Cancel` with `The order is gone`. |
| 5 | Open `SHOP-13`. | One step, `Give 5 stars`, with `The stars are shown`. |

## UAT-S06-08 Fields that are missing or empty

**Role:** QA lead (Leo). **Priority:** high. **Covers:** AC9.
**In place first:** `CART-2` in Shop is unchanged: priority medium, status active, tag `smoke`, approved.

| # | Step | Expected result |
|---|---|---|
| 1 | Choose `reordered.csv` and open the preview. | `CART-2` is changed. The preview says that it loses the tag `smoke`. It shows 1 step, because the step stays. |
| 2 | Import it and open `CART-2`. | No tag. The default priority, medium. The precondition, the step, the status active and the approval are as before. |

## UAT-S06-09 Accents and separators

**Role:** QA lead (Leo). **Priority:** high. **Covers:** AC11.
**In place first:** Move Shop. Stands alone.

| # | Step | Expected result |
|---|---|---|
| 1 | Open the preview of each of the nine `names` files. | Each shows `contraseña`, `größe` and `façade` correctly, in two columns. |

## UAT-S06-10 Files that are too big

**Role:** QA lead (Leo). **Priority:** high. **Covers:** AC10.
**In place first:** Limit Shop. Stands alone.

| # | Step | Expected result |
|---|---|---|
| 1 | Choose `too-big.csv`. | You are told at once that it is over 5 MB, and what you can do. |
| 2 | Choose `5001.csv`. | You are told that 5,000 is the most, and can split the file. |
| 3 | Choose `just-under.csv`. | It is read, and the preview opens. |
| 4 | Choose `50001-steps.csv`. | You are told that 50,000 steps is the most, and how many the file has. |
| 5 | Choose `50000-steps.csv`. | It is read, and the preview opens with 5,000 new. |

## UAT-S06-11 A team moves from Qase

**Role:** QA lead (Leo). **Priority:** high. **Covers:** AC18, AC19, answers 5, 6 and 8.
**In place first:** Qase Shop.

| # | Step | Expected result |
|---|---|---|
| 1 | Choose `SHOP-2027-01-01.csv`. | It says that this is a Qase export. The whole mapping is filled in. The prefix `SHOP-` is suggested from the name of the file. |
| 2 | Open the preview. | 6 new, 0 errors. The 3 rows for suites are named as such and are not errors. |
| 3 | Look for what will not come along. | `severity`, `type`, `behavior`, `layer`, `milestone` and `is_flaky` are listed, each with the number of test cases. |
| 4 | Find out what becomes of the suites. | The suites become tags. Those that are too long or have a comma are shown with what was changed. You understand which suite a shortened tag stands for. |
| 5 | Import, and open `SHOP-1`. | Three steps with quotes, slashes and accents as in Qase. The kind is automated. The preconditions have the description and the preconditions, each under its own heading. The tag names the suites `ui` and `Cart`. |
| 6 | Open `SHOP-2` and `SHOP-3`. | No "None" in `SHOP-2`. `SHOP-3` has the postcondition under its own heading. |
| 7 | Find the test cases of the suite `Visa` with the tag filter. | Only `SHOP-4`. `SHOP-5` has another tag. Both show the end of the path. |
| 8 | Judge how the tags read. | You recognise your suites. Note any sign that you cannot explain. |

## UAT-S06-12 The real export from Qase

**Role:** the owner of the file. **Priority:** high. **Covers:** AC18 with the real file.
**In place first:** the real Qase export of 2026-12-31, on your own computer. It can only be run on a computer that has the file. Somebody who runs it without Qase compares with the content of the file instead, and says so in the run.

Keep the file outside the repo. Do not write words from it in the repo, in a run or in a chat. Numbers are fine.

You need about half an hour, a spreadsheet program, and Qase open in another window.

| # | Step | Expected result |
|---|---|---|
| 1 | In a terminal, in the folder of the repo, run `docker compose up -d --wait`, then `cd backend`, `uv sync` and `uv run alembic upgrade head`. | No error. The database has the tables of this slice. |
| 2 | Start the API and the UI in two terminals, as under "Run it" in `CLAUDE.md`. Open http://localhost:5173 and sign in with `SUPERADMIN_EMAIL` and `SUPERADMIN_PASSWORD` from `.env`. | You see your projects. |
| 3 | Make a new project called `Qase trial`. Open it, and choose "Import" above the empty list. | "Choose a file". |
| 4 | Choose the export. Keep the name it got from Qase. | "This is an export of Qase", and most columns have a field. |
| 5 | Look at the example under the column `tags`. Note which sign is between two tags: a comma, a semicolon or something else. | A comma. With any other sign, two tags would become one. Write down the sign, because this is a problem to report. |
| 6 | Find "In front of keys that are only a number". Enter `SHOP-`, unless it is there already. Leave the tick for suites on. Press "Preview". | **499 new, 0 changed, 0 unchanged, 0 with errors.** |
| 7 | Read "Not imported". | **84 rows that are suites and not cases.** Also each column that is left out, with the number of test cases that use it. You miss nothing that is not in this list. |
| 8 | Look for a table of suites with a changed tag. It is only there if a path is too long, or has a comma or a capital letter. If there is one, read it from top to bottom. | You recognise each suite from its tag. A long path starts with `…` and keeps its end. A comma became a semicolon. Write down how many suites are in the table, and whether signs such as `~aku5ke` disturb you. |
| 9 | Press "Import", with a clock. | "499 cases created" and 0 skipped, in less than 20 seconds. |
| 10 | Go to the list of test cases. Press "Export", choose your separator, then "Download CSV". Open the file in a spreadsheet program. In an empty cell, enter `=COUNT(H:H)`, or `=CONTAR(H:H)` in Spanish. Column H is `step`. | **3120**, the number of steps. |
| 11 | Open "Tags". Count the tags that start with `suite:`. | 81. Fewer only if two suites have exactly the same path. |
| 12 | Choose three suites that you know well. Press each tag, and compare the number of test cases with the same suite in Qase, without the suites inside it. | The same numbers. |
| 13 | Open five test cases next to Qase: the first, the last, one with many steps, one with quotes and slashes, and one with accents. | The same title, steps, expected results and test data, in the same order. No `\/` or `\"` is left, unless the text in Qase has it too. Description, preconditions and postconditions are each under their own heading. None of them says only "None". |
| 14 | Open a test case that has two or more tags in Qase. | Each tag is a tag of its own, next to the one for the suite. |
| 15 | Import the same file again, with the same prefix, up to the preview. | **0 new, 0 changed, 499 unchanged.** There is nothing to import. |
| 16 | If you do not need the trial any more: a project cannot be deleted on the screen. `uv run python -m tms clear` in `backend` deletes **all** local data except the superadmin, and asks first. | Only if you want that. |

## UAT-S06-13 A lead decides what becomes a tag

**Role:** QA lead (Leo). **Priority:** medium. **Covers:** AC2, AC19, answers 6 and 7.
**In place first:** Qase Two.

| # | Step | Expected result |
|---|---|---|
| 1 | Choose `SHOP-2027-01-01.csv`, turn the suites off, and let `type` become a tag. | Both can be found without help. |
| 2 | Open the preview. | `type` is no longer in the list of what is left out. The suites are in it. |
| 3 | Import, and open `SHOP-1`. | The tag `type: security`, and no tag for the suite. |

## UAT-S06-14 Someone edits while a lead reads the preview

**Role:** QA lead (Leo) and QA engineer (Mia), each in their own window. **Priority:** high. **Covers:** AC5.
**In place first:** `CART-3` in Shop has the title `Change the number of articles`. A file `three.csv` with `Key,Title`, in which `CART-3` is called `Change the quantity`.

| # | Step | Expected result |
|---|---|---|
| 1 | As Leo, open the preview of `three.csv`. | 1 changed. |
| 2 | As Mia, change the title of `CART-3` to `Change the quantity` and save. As Leo, import. | Nothing is imported. Leo is told that test cases changed in the meantime, and sees a new preview with 1 unchanged. |
| 3 | Look at the history of `CART-3`. | Only Mia's version is new. |

## UAT-S06-15 The connection is lost during an import

**Role:** QA lead (Leo). **Priority:** high. **Covers:** AC7, screens.
**In place first:** Move Shop. A file `net.csv` with `Title` and the rows `Net one` and `Net two`, without keys, so that a second import would be seen.

| # | Step | Expected result |
|---|---|---|
| 1 | Open the preview. Cut the connection, and import. | You are told that the server cannot be reached and that it is safe to try again. The preview is still there. |
| 2 | Restore the connection and try again. | 2 new. |
| 3 | Start again with the same file. This time, lose only the answer: the server gets the request, but the browser loses the connection. | You are told that the answer did not come, and can try again. |
| 4 | Try again. | 2 new. The list has `Net one` and `Net two` twice each (from step 2 and from step 3), not three times. |
| 5 | Import the file once more with a double click on the button. | They are in the list three times each, not four. |

## UAT-S06-16 The session runs out, or Leo leaves too early

**Role:** QA lead (Leo). **Priority:** high. **Covers:** screens.
**In place first:** Move Shop, `cells.csv`.

| # | Step | Expected result |
|---|---|---|
| 1 | Choose the file, fill in the prefix `LATE-`, and open the preview. Go to the test cases with the menu. | You are asked before leaving. If you stay, everything is still there. |
| 2 | Let the session run out, and import. | You can sign in again. |
| 3 | Sign in. | You come back to the import. You do not have to do everything again, or you are told clearly what to do. Nothing was imported without you. |
| 4 | Finish the import. Then leave with the menu. | `LATE-12` and `LATE-13` are there. You are not asked, because nothing is left to lose. |

## UAT-S06-17 A viewer exports what he sees

**Role:** viewer (Sam). **Priority:** high. **Covers:** AC12, AC15, screens.
**In place first:** case 03. Signed in as Sam, on Shop.

| # | Step | Expected result |
|---|---|---|
| 1 | Filter the list by the tag `smoke`, and note the keys. Export it as CSV. | You can tell before the download that only the filtered ones are exported, and which separator the file will have. The file has exactly these keys. |
| 2 | Add the priority high to the filter, and export it as JSON. | Only the test cases with both. |
| 3 | Remove the filters and export as CSV. | All test cases that are not archived. |
| 4 | Search for `nothing like this`, and look for the export. | "No cases match". There is no download. |
| 5 | Look for "Import". | It is not offered to a viewer. |
| 6 | Show the archived ones and export. | The file has what the list shows. |
| 7 | Cut the connection and export. | You are told, and can try again. |

## UAT-S06-18 There and back with the sample project

**Role:** QA lead (Leo). **Priority:** high. **Covers:** AC13.
**In place first:** the sample project `web-shop` from `seed`, with Leo as QA lead. Stands alone.

| # | Step | Expected result |
|---|---|---|
| 1 | Export all test cases as CSV with commas, and choose the file in the import. | It is recognised as an export of the TMS. All are unchanged, 0 errors. |
| 2 | Do the same with semicolons, and with JSON. | All are unchanged. |
| 3 | Do all three with Shop, which has `TXT-1` to `TXT-4` and `LOG-1`. | All are unchanged. |

## UAT-S06-19 A lead edits an export in a spreadsheet and brings it back

**Role:** QA lead (Leo). **Priority:** high. **Covers:** AC13, shared steps.
**In place first:** case 08. On Shop.

| # | Step | Expected result |
|---|---|---|
| 1 | Filter by the tag `login` and export it as CSV, with your separator. | The separator of your program is chosen already, or you can find out which one it is. |
| 2 | **[Spreadsheet]** Open it, change the title of `LOG-1` to `See old orders and invoices`, and save it as CSV. | One column for each field, one row per step, and accents as in the TMS. |
| 3 | Choose the saved file. | 1 changed, `LOG-1`. All others are unchanged. No warning about a shared step. |
| 4 | Import it, and open `LOG-1`. | The new title, version 2. The shared step is still linked. |
| 5 | Choose `link-changed.csv` and open the preview. | There is a warning that `LOG-1` loses its link to the shared step. |
| 6 | Import it, and open `LOG-1`. | The steps are as in the file, without the shared step. The shared step itself is not changed. |

## UAT-S06-20 A spreadsheet does not run what is in a test case

**Role:** viewer (Sam), and QA lead (Leo) for step 6. **Priority:** high. **Covers:** AC13, AC14.
**In place first:** Shop.

The export puts a `'` in front of `=`, `+`, `-` and `@`, wherever a program could start a cell with them: at the start of a text, and after each comma, semicolon, tab or line break in it.

| # | Step | Expected result |
|---|---|---|
| 1 | Export all as CSV with your separator. **[Spreadsheet]** Open it. | One column for each field. The title of `TXT-1` is shown as the text `'=1+1`, not as 2. The title of `TXT-2` is the text of the formula with a `'` in front, not a link. The cells with `-5 articles`, `@home` and `+1 article` are text. |
| 2 | Look at the accents. | `contraseña` is right. |
| 3 | Look at `TXT-3`. | The title is `a,'=1+1` and the expected result is `Result;'=SUM(40+2)`, each in one cell. Nothing shows 2 or 42. In the precondition, the lines are `'- low` and `'- high`. |
| 4 | Export all as CSV with the other separator, and open it with a double click too. | All may be in one column or cut into other cells, because the separator is wrong. No cell is a formula, and nothing shows 2 or 42. |
| 5 | In the TMS, open `TXT-3` and `TXT-4`. | The text is as before, without added signs. |
| 6 | As Leo, choose both files in the import, one after the other. | All are unchanged. |

## UAT-S06-21 Who may import

**Role:** all. **Priority:** high. **Covers:** AC15.
**In place first:** Shop.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, look at the list, then open the address of the import. | No "Import" in the list. At the address she is told that it needs a QA lead or admin, with a way back. She can export. |
| 2 | As Sam, open the address of the import. | The same. |
| 3 | As Otto, open the list and the import of Shop by address. | The project is not found. He learns nothing about it. |
| 4 | **[Request]** As Mia and Sam, send a preview and an import. As Otto, send these and an export. | `403` for Mia and Sam. `404` for Otto. |
| 5 | As Ana, open the import. | She can use it like Leo. |
| 6 | As Leo, open the preview of a file with `CART-1` in Empty Shop. | New. Nothing tells that the key exists in Shop or Mobile. |
| 7 | As Leo, open a preview in Shop. As Ana, make him a viewer. As Leo, import. | Nothing is imported. He is told that he has no right to it any more. Make him a QA lead again. |
| 8 | As Ana, read what the roles can do where you choose one. | Importing is named for QA leads, exporting for viewers. |

## UAT-S06-22 An admin can find out who imported what

**Role:** admin (Ana). **Priority:** medium. **Covers:** AC15.
**In place first:** case 03.

| # | Step | Expected result |
|---|---|---|
| 1 | **[Database]** Read the audit rows of Shop from the time of case 03. | One for the import itself and one for each of the 5 test cases created or changed, all with `user:` and Leo's id. None for `CART-2`. |
| 2 | On the screen, open the history of `CART-1`. | Version 2, by Leo Park. |

## UAT-S06-23 An import on a phone

**Role:** QA lead (Leo). **Priority:** medium. **Covers:** screens.
**In place first:** Phone Shop. A window of 375 x 667.

| # | Step | Expected result |
|---|---|---|
| 1 | Choose `team-cases.csv`, map `Blocker`, and open the preview. | Every step fits the width. Nothing needs sideways scrolling to be read. |
| 2 | Read the errors. | Row, key and reason belong together. |
| 3 | Import and read the result. | It works, and the result is in sight. |
| 4 | Export the list. | It can be found and works. |

## UAT-S06-24 A large import

**Role:** QA lead (Leo). **Priority:** medium. **Covers:** AC17, screens.
**In place first:** Limit Shop. Stands alone.

| # | Step | Expected result |
|---|---|---|
| 1 | Choose `2000.csv` and open the preview. | While it is read, you see that something happens. 2,000 new. |
| 2 | Import it, with a clock. | You see that it is importing, and the button cannot be used again. Done in under 20 seconds. |
| 3 | Look at the list, and open the last test case. | 2,000 test cases. Five steps in order. |

## UAT-S06-25 A file from another tool, mapped by hand

**Role:** QA lead (Leo). **Priority:** medium. **Covers:** AC2, AC3.
**In place first:** Word Shop.

| # | Step | Expected result |
|---|---|---|
| 1 | Choose `zephyr-like.csv`. | Key, title and status are suggested. |
| 2 | Map the other columns: the objective to the preconditions, the folder to a tag, and the three columns with steps. Map `Approved` to active. | Every field can be found and told apart. You see what is in a column, so that you can decide. |
| 3 | Open the preview. | 2 new, 0 errors, nothing left out. |
| 4 | Import, and open `ZED-T1`. | Two steps, the first with the test data `shoes`. Status active. The precondition has the objective. A tag has the folder. |

## UAT-S06-26 An import with only the keyboard

**Role:** QA lead (Leo). **Priority:** medium. **Covers:** screens.
**In place first:** Phone Shop. `team-cases-fixed.csv`.

| # | Step | Expected result |
|---|---|---|
| 1 | Go to the import and choose the file, with Tab, Enter and the dialog of the system. | The focus can always be seen. |
| 2 | Map `Blocker`, open the preview, show only the new ones, and import. | All is possible. After each step of the wizard, the focus is at its start, not lost. |
| 3 | Export the list as CSV. | The menu opens and closes with the keyboard. |

## UAT-S06-27 Earlier slices still work

**Role:** QA engineer (Mia), QA lead (Leo). **Priority:** high. **Covers:** S01 to S05.
**In place first:** Shop, after the cases above.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, write a new test case without a key, with a new tag. | It is saved. Its automatic key is not one of the imported ones. |
| 2 | Edit the imported `NEW-1`, and compare its versions. | Version 2, and the comparison shows the change. |
| 3 | Find `NEW-1` with the search box and with the tag filter. | Found both times. |
| 4 | Submit `NEW-1` for review. As Leo, approve it. | Approved, version 2. |
| 5 | As Leo, archive `NEW-2` and restore it. | Both work. |
| 6 | Sign out. | The sign-in page. |

## UAT-S06-28 The answer is lost, and Leo goes back instead of trying again

**Role:** QA lead (Leo), and Mia in another window to count. **Priority:** high. **Covers:** AC7, screens.
**In place first:** Dup A, Dup B and Dup C, all empty. `net.csv` from case 15, and `net-area.csv` with `Title,Area` and the rows `Net one,cart` and `Net two,cart`. Added during run 01. Stands alone.

"Lose the answer" means: the server gets the request, but the browser loses the connection, as in case 15, step 3. Mia counts the test cases in the list, so that Leo can stay on his page.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, count the test cases of Dup A. As Leo, open the preview of `net.csv` there, import, and lose the answer. Count again. | 0 before, 2 after. Leo is told that the answer did not come, that the import may have worked, and whether trying again is safe. |
| 2 | As Leo, go back to the columns, change nothing, and open the preview again. | You are told that the last import may have worked, and that importing now does not import twice. |
| 3 | Import, and count. | Still 2. |
| 4 | In Dup B, import `net.csv` and lose the answer. Go to the test cases with the menu. | Before you leave, you are told that the import may have worked. |
| 5 | In Dup C, import `net-area.csv` and lose the answer. Go back, let `Area` become a tag, and open the preview again. | This is another import now. You are told that the last one may have worked, and to look at the test cases first. |
| 6 | Import without agreeing to anything, and count. | Nothing is imported. Still 2. You have to confirm that you looked. |
| 7 | Go back, choose `net.csv` instead, and open the preview. | The same warning as in step 5. |
