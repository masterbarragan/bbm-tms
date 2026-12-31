# UAT test cases: S03 Tags and search

These cases follow whole tasks through the screens, as the people who will use the TMS. They were written on 2026-12-30 from `docs/specs/S03-tags-and-search.md` and `docs/slices.md`, before the app was opened. Results are recorded in `docs/uat/runs/`.

Steps say what the person wants to do, not which button to press. If a tester cannot find the way from the screen alone, that is a finding.

"Case" can mean two things here. A **UAT case** is a test in this document. A **test case** is what the people in it write in the TMS.

## Before you start

- Use a separate, empty database and your own copy of the app on localhost. `CLAUDE.md` has the commands for a second copy, under "In a worktree". Create the superadmin with the command there.
- Create the people, projects, test cases and tags below before UAT case 01. You may do this with requests or a script, because S01 and S02 already tested those screens. Tagging on the screen is tested in cases 08 to 11.
- Run the cases in order. Later ones depend on what earlier ones changed. If you skip or repeat a case, check its "In place first" line, and note the difference in the run.
- Use a private window or a separate browser for each person who is signed in at the same time.
- Never write a password or token in these documents. Keep them in a scratch file outside the repo.

Some steps cannot be done on a screen. They are marked:

| Mark | Meaning |
|---|---|
| **[Request]** | Send a request to the API or `/mcp`, the way a script or an AI agent would |
| **[Database]** | Look in the test database with a database client |
| **[Terminal]** | Run a command in a terminal |

All other steps are done on the screen, with a mouse or keyboard.

### People

Choose a different password of at least 12 characters for each person.

| Person | Email | Web Shop | Old Shop | Big Shop | New Shop | Mobile App |
|---|---|---|---|---|---|---|
| Ana Ruiz | ana.ruiz@example.com | Admin | Admin | Admin | Admin | Viewer |
| Leo Park | leo.park@example.com | QA lead | QA lead | QA lead | none | none |
| Mia Stone | mia.stone@example.com | QA engineer | QA engineer | QA engineer | QA engineer | none |
| Sam Reed | sam.reed@example.com | Viewer | Viewer | none | Viewer | none |
| Otto Berg | otto.berg@example.com | none | none | none | none | Admin |

### Web Shop (`web-shop`): 13 test cases

Create them in this order. Enter the steps exactly as they are, because the searches depend on the words. Where the table says nothing, the priority is medium, the kind manual and the status draft.

| Key | Title | Steps (actions) | Details | Tags |
|---|---|---|---|---|
| `TC-1` | Pay with a saved card | Open the cart. Choose the saved card. Pay. | high, active | `smoke`, `payments` |
| `TC-2` | Open the cart | Press the cart icon. | | `smoke` |
| `TC-3` | Pay by bank transfer | Choose bank transfer. | low, active | `payments` |
| `TC-4` | Restablecer la contraseña | Pedir un enlace nuevo. | | `account` |
| `TC-5` | Check out as a guest | Choose a saved address. Pay with a new card. | critical, automated, active | `checkout` |
| `TC-6` | Reset a forgotten password | Ask for a reset link. | | `account` |
| `TC-7` | Print an invoice | Open the order. | | none |
| `TC-8` | Buscar un artículo en el catálogo | Escribir el nombre. | | none |
| `TC-9` | Apply a discount code | Enter the code. | | none |
| `TC-10` | Cancel an order | Open the order. | | none |
| `TC-11` | Sort the search results | Sort by price. | | none |
| `TC-12` | Sign in with a wrong password | Enter a wrong password. | | none |
| `SHOP-T101` | Repeat an earlier payment | Repeat the steps of TC-1. | | none |

### Old Shop (`old-shop`): 40 test cases moved over from Zephyr

- `ZP-T1` to `ZP-T30` have the titles `Checkout 01` to `Checkout 30`. `ZP-T31` to `ZP-T40` have the titles `Account 01` to `Account 10`. Each has one step with the action `Follow the old script`.
- `ZP-T40` is archived, after it was tagged.

| Tag | Test cases that have it |
|---|---|
| `old` | `ZP-T1` to `ZP-T28` |
| `regression` | `ZP-T29` and `ZP-T30` |
| `smok` | `ZP-T1` to `ZP-T6` |
| `zephyr` | `ZP-T1`, `ZP-T2` and `ZP-T31` to `ZP-T40`, so 12 in all, one of them archived |
| `tmp` | none |

### Big Shop (`big-shop`): 2,000 test cases

- Create them in order without a key, so they get `TC-1` to `TC-2000`. The title is `Flow 0001` to `Flow 2000`, with the same number as the key. Each has one step with the action `Follow the flow`.
- Two have another title and step: `TC-700` is `Refund a damaged parcel to a gift card`, with the action `Ask for the refund`. `TC-1400` is `Cambiar la dirección de envío`, with the action `Abrir el pedido`.
- Priorities take turns in the order low, medium, high, critical, so there are 500 of each. `TC-4`, `TC-8` and so on are critical.
- Every sixteenth one (`TC-16`, `TC-32`, up to `TC-2000`) has the tag `nightly`. That is 125 test cases, all critical.

### The other projects

| Name | Short name | Test cases and tags |
|---|---|---|
| New Shop | `new-shop` | none |
| Mobile App | `mobile-app` | `TC-1` `Pay with a saved card in the app`, with the tags `smoke` and `offline` |

### Acceptance points

| ID | Point in the spec | Cases |
|---|---|---|
| AC1 | Key first | 01, 02, 19 |
| AC2 | Words | 01, 02 |
| AC3 | Typing mistakes, capitals and accents | 01, 02, 19 |
| AC4 | Tags, all or any | 03, 19 |
| AC5 | Filters together, and in the address | 03, 04, 18 |
| AC6 | Paging | 05, 18, 19 |
| AC7 | Sorting | 01, 05 |
| AC8 | Fast enough | 02, 25 |
| AC9 | Quick search | 06, 07, 22, 23, 24 |
| AC10 | Tag a case | 08, 09, 14, 22, 23, 26 |
| AC11 | Many at once | 10, 11, 18, 29, 31 |
| AC12 | Rename a tag | 12, 15, 18 |
| AC13 | Delete a tag | 13, 15, 18 |
| AC14 | Roles | 16, 18, 20, 30 |
| AC15 | Isolation | 17, 18, 20 |
| AC16 | Audit | 21 |
| AC17 | MCP | 19, 20 |
| Screens | Empty, loading and error states, phone width, keyboard, sample data | 04, 22, 23, 24, 28, 29, 31 |
| S01, S02 | Earlier slices still work | 07, 14, 26, 27 |

**Left out, because a person cannot see them:**

- The part of AC8 about `EXPLAIN` and the indexes. It needs the exact SQL that the app sends. Case 25 measures the time.
- The part of AC16 about writing the audit row in the same transaction.
- Whether the upgrade makes test cases from before S03 searchable. It needs a database made by the older version. This matters to a team that upgrades, so it must be checked.
- The announcement of the number of results to screen readers, unless the tester has one. Case 23 covers working with only the keyboard.

`slice-verifier` and the automated tests cover these.

---

## UAT-S03-01 A tester finds a test case from the little they remember

**Role:** QA engineer (Mia). **Priority:** high. **Covers:** AC1, AC2, AC3, AC7.
**In place first:** the starting data. Signed in as Mia, on the Web Shop list.

In each step, replace the words of the step before.

| # | Step | Expected result |
|---|---|---|
| 1 | Look at the list before searching. | It shows 13 test cases, newest first, so `SHOP-T101` is at the top. The tags of `TC-1` are shown. It is clear where to search. |
| 2 | Search for `tc-1`, in small letters. | `TC-1` is first. `TC-10`, `TC-11` and `TC-12` come next. `SHOP-T101`, which only mentions TC-1 in a step, comes after them. |
| 3 | Search for `saved card`. | `TC-1` is first, because the words are in its title. `TC-5` comes after it, although only its steps have the words. |
| 4 | Search for `saved ca`, as if you were still typing. | `TC-1` and `TC-5` are found again. |
| 5 | Search for `card saved`, in the other order. | `TC-1` and `TC-5` are found again. |
| 6 | Search for `pay wiht a savd card`. | `TC-1` is found. |
| 7 | Search for `contrasena`, then for `CONTRASEÑA`. | `TC-4`, "Restablecer la contraseña", is found both times. The title is shown with its accents. |
| 8 | Search for `articulo catalogo`. | `TC-8` is found. |
| 9 | Look at the sort order while there are words in the search. | It says that the best match comes first. |
| 10 | Remove the words. | All 13 are back, newest first. |

## UAT-S03-02 A QA lead finds one test case among 2,000, with a typo or in Spanish

**Role:** QA lead (Leo). **Priority:** high. **Covers:** AC1, AC2, AC3, AC8.
**In place first:** signed in as Leo, on the Big Shop list.

| # | Step | Expected result |
|---|---|---|
| 1 | Search for `parcel dam`. | `TC-700`, "Refund a damaged parcel to a gift card", is found. The answer appears without a wait you would notice. |
| 2 | Search for `refnd a damagd parcel to a gift crd`. | `TC-700` is the first result, as quickly as before. |
| 3 | Search for `direccion envio`. | `TC-1400`, "Cambiar la dirección de envío", is the first result. |
| 4 | Search for `cambiar la direcion de envio`, with a spelling mistake. | `TC-1400` is the first result. |
| 5 | Search for `tc-700`. | `TC-700` is the first result. |
| 6 | Search for `flow 1234`. | `Flow 1234` is the first result. The number of results is shown. |
| 7 | Open `Flow 1234`, then press the browser's Back button. | You are back on the results for `flow 1234`, not on the whole list. |

## UAT-S03-03 A QA engineer narrows the list with tags and filters, and shares it

**Role:** QA engineer (Mia), then viewer (Sam). **Priority:** high. **Covers:** AC4, AC5.
**In place first:** signed in as Mia, on the Web Shop list. Sam is signed in, in another window.

| # | Step | Expected result |
|---|---|---|
| 1 | Filter by the tags `smoke` and `payments`. | Only `TC-1` is shown. The screen says that a test case must have all the chosen tags. |
| 2 | Change this to any of the tags. | `TC-1`, `TC-2` and `TC-3` are shown. |
| 3 | Clear the filters. | All 13 are back, and no filter looks chosen. |
| 4 | Filter by the priorities high and critical. | `TC-1` and `TC-5` are shown. |
| 5 | Add the kind automated and the status active. | Only `TC-5` is left. You can see at a glance which filters are on. |
| 6 | Take the kind away again and search for `card`. | `TC-1` and `TC-5` are shown, with `TC-1` first. |
| 7 | Reload the page. | The same list, the same words and the same filters. |
| 8 | Copy the address. Open it as Sam. | Sam sees the same two test cases, with the same words and filters. |
| 9 | Sign out as Sam. Open the address again and sign in as Sam. | Sam sees the same filtered list, not the whole one. |
| 10 | As Mia, open `TC-5`, then press the browser's Back button. | The filtered list is still there. |

## UAT-S03-04 A person who finds nothing knows why, and what to do next

**Role:** QA engineer (Mia), then viewer (Sam). **Priority:** medium. **Covers:** AC5, screens.
**In place first:** signed in as Mia, on the Web Shop list.

| # | Step | Expected result |
|---|---|---|
| 1 | Search for `xylophone`. | It says "No cases match" and offers "Clear filters". It does not say that the project has no test cases. |
| 2 | Clear the filters. | All test cases are back, and the search field is empty. |
| 3 | Search for three spaces. | It counts as no search. All test cases are shown, without an error. |
| 4 | Search for `100% "sure" & (done)`. | It says "No cases match", or lists test cases. There is no error. |
| 5 | Paste a text of more than 200 characters into the search. | You are told that the search text is too long, or you can see that it was shortened. The page still works. |
| 6 | Search for `card` and filter by the tag `checkout` and the priority low. Then remove only the priority. | First "No cases match", then `TC-5`. The words and the tag stayed. |
| 7 | Open the address of the Web Shop list with `?tag=does-not-exist` at the end. | It says "No cases match" and offers "Clear filters". You can see which tag is chosen. |
| 8 | Open New Shop, which has no test cases. | The text from S02 is there: it explains what a test case is and offers to create one. It does not say "No cases match". |
| 9 | Open the tags page of New Shop. | It explains what tags are for, and offers to create one. |
| 10 | Sign in as Sam and open the tags page of New Shop. | It explains what tags are for. It does not offer to create one. |

## UAT-S03-05 A QA lead reads through a long result, in different orders

**Role:** QA lead (Leo), with QA engineer (Mia) at work at the same time. **Priority:** high. **Covers:** AC6, AC7.
**In place first:** `Flow 0001` to `Flow 2000` are unchanged in Big Shop. Leo and Mia are signed in, each in their own window, on the Big Shop list.

| # | Step | Expected result |
|---|---|---|
| 1 | As Leo, look at the list. | It says 2,000 in total. `Flow 2000` is first, and 50 are shown. |
| 2 | Sort by title. | "Cambiar la dirección de envío" is first and `Flow 0001` second. |
| 3 | Sort by priority. | Test cases of the same priority are together, and the most important ones are first or last. You can tell which from the screen. |
| 4 | Filter by the tag `nightly` and sort by title. | It says 125 in total. The first row is `Flow 0016`, and the last one shown is `Flow 0800`. |
| 5 | As Mia, create a test case with the title `Flow 0900 extra` and the tag `nightly`. | It is saved. |
| 6 | As Leo, load more. | The next row after `Flow 0800` is `Flow 0816`. The first 50 stay, and you do not lose your place. |
| 7 | Load more until there is nothing left. | The list ends with `Flow 2000`. All 125 from the start are there exactly once. `Flow 0900 extra` may be there too, at most once. |
| 8 | Search for `flow` as well, with the tag still on. Choose best match and load everything. | 126 test cases, each exactly once. |
| 9 | Sort by last change, with the words still there. | `Flow 0900 extra` is first. |
| 10 | Choose best match again and remove the words. | The list shows a normal order, newest first. There is no error, and best match no longer looks chosen. |

## UAT-S03-06 A tester jumps to a test case with quick search

**Role:** QA engineer (Mia). **Priority:** high. **Covers:** AC9.
**In place first:** signed in as Mia, on the Big Shop list. On a Mac, use `Cmd+K`.

| # | Step | Expected result |
|---|---|---|
| 1 | Press `Ctrl+K`. | A search box opens over the page, with the cursor in it. A hint says what you can search for. The browser's own search does not open. |
| 2 | Type `flow`. | Up to 8 test cases are listed while you type, each with its key and title. |
| 3 | Go down with the arrow keys and up again. | You can always see which test case is chosen. |
| 4 | Replace the text with `parcel dam` and press Enter on `TC-700`. | "Refund a damaged parcel to a gift card" opens, and the search box is closed. |
| 5 | Open the search with the "Search" button. Quickly type `flow`, then at once replace it with `cambiar`. | The list ends with `TC-1400`. Results for `flow` do not come back. |
| 6 | Replace the text with `xylophone`. | It says "No cases match" and shows the word you typed. |
| 7 | Press Escape. | The box is closed, and the focus is on the "Search" button again. |
| 8 | Open quick search, type `flow 12` and choose "See all results". | The list opens with the words `flow 12` in its search field, and shows those results. |
| 9 | Go to the members page and press `Ctrl+K`. Then do the same on the tags page. | The search box opens on both. |
| 10 | Open Web Shop, press `Ctrl+K` and type `tc-1`. | `TC-1` is first, and it is "Pay with a saved card" of Web Shop. Nothing from Big Shop is listed. |

## UAT-S03-07 A tester looks something up in the middle of an edit

**Role:** QA engineer (Mia). **Priority:** high. **Covers:** AC9, and unsaved work from S02.
**In place first:** signed in as Mia, on the page of `TC-10` in Web Shop.

| # | Step | Expected result |
|---|---|---|
| 1 | Start editing `TC-10`. Change the title to `Cancel an order before it ships`. Add a step with the action `Check the refund`, and leave the cursor in that field. | The form shows your text. |
| 2 | Press `Ctrl+K` and search for `invoice`. | The search box opens over the form and finds `TC-7`. |
| 3 | Press Escape and type ` and the email` at once. | The cursor was back in the same field. The action is `Check the refund and the email`. |
| 4 | Press `Ctrl+K`, search for `invoice` and press Enter. | Before you leave the form, you are asked about your unsaved changes. |
| 5 | Choose to stay. | Your title and the new step are still in the form. The question and the search box are gone. |
| 6 | Press `Ctrl+K`, search for `invoice`, choose "See all results", and choose to stay again. | You are asked again. Your text is still there. |
| 7 | Save. | You are not asked anything. `TC-10` is at version 2 with your title and the new step. |
| 8 | Press `Ctrl+K`, search for `invoice` and press Enter. | `TC-7` opens without a question. |

## UAT-S03-08 A QA engineer tags a test case

**Role:** QA engineer (Mia). **Priority:** high. **Covers:** AC10.
**In place first:** `TC-7` is at version 1 without tags. Signed in as Mia, on the page of `TC-7` in Web Shop.

| # | Step | Expected result |
|---|---|---|
| 1 | Start editing `TC-7` and find the place for tags. | It is clear how to pick an existing tag and how to add a new one. |
| 2 | Type `check` and pick `checkout` from what is offered. | The tag `checkout` is added. |
| 3 | Type `Smoke Test`, with capitals, and add it as a new tag. | It is added. You see `smoke test` in small letters now or after saving. |
| 4 | Save. | The page shows the tags `checkout` and `smoke test`. You are told that it was saved without a new version. It is still at version 1. |
| 5 | Go to the list. | `TC-7` has both tags. |
| 6 | Edit `TC-7` again. Remove `checkout`, change the title to `Print an invoice as PDF`, and save. | It is at version 2 with the new title and only `smoke test`. |
| 7 | Create a new test case with the title `Remember a card for later` and the tags `payments` and `smoke test`. | It is saved with the next free key and both tags. `smoke test` was offered as an existing tag. |
| 8 | On the list, filter by the tag `smoke test`. | The new test case and `TC-7` are shown. |
| 9 | Edit `TC-7` and save without changing anything. | You are told that nothing was changed. |

## UAT-S03-09 A person who types a wrong tag is told what to do

**Role:** QA engineer (Mia). **Priority:** medium. **Covers:** AC10.
**In place first:** case 08 passed. Signed in as Mia. `TC-11` has no tags. She is editing it, and has changed the title to `Sort the search results by price`.

| # | Step | Expected result |
|---|---|---|
| 1 | Add the tag `  Smoke    TEST  `, with extra spaces. | It becomes the existing tag `smoke test`. |
| 2 | Add `smoke test` a second time. | It is on the test case only once. |
| 3 | Add `web, mobile`, as in a list from Zephyr. | No tag with a comma is made. You are told that a tag cannot have a comma, or you see two separate tags, `web` and `mobile`, before you save. |
| 4 | Remove what step 3 added. Add a tag of 51 characters, such as the letter `a` 51 times. | You are told at the tags field that a tag can have up to 50 characters, now or when you save. |
| 5 | Remove it. Try to add only spaces, then press Enter in the empty field. | No empty tag is added, and the form is not saved. |
| 6 | Add the tags `t1` to `t20` as well, so there are 21. Save if you can. | You are told that a test case can have up to 20 tags. Your title and tags are still in the form. |
| 7 | Remove `t1` to `t20` and save. | It is at version 2 with your title and the tag `smoke test`. |
| 8 | Start editing it, type `half a tag` into the tags field, do not add it, and save. | The tag is saved with the rest, or you are told about it. The text does not vanish without a word. |
| 9 | Open the tags page. | None of `t1` to `t20` is there, and no tag of 51 letters. |

## UAT-S03-10 A QA engineer tags 30 test cases after moving from Zephyr

**Role:** QA engineer (Mia). **Priority:** high. **Covers:** AC11.
**In place first:** the starting data of Old Shop. Signed in as Mia, on the Old Shop list.

| # | Step | Expected result |
|---|---|---|
| 1 | Look at the list. | It says 39 in total, because one is archived. The tags of each test case are shown. |
| 2 | Search for `checkout`. | It says 30, and all 30 are on the page. |
| 3 | Select all 30. | You do not have to select them one by one. It says that 30 are selected. |
| 4 | Choose to add the tag `regression` and to remove the tag `old`, in one go. | Before you apply it, you can read what will be added and removed, and to how many test cases. |
| 5 | Apply it. | You are told that 28 test cases were changed and 2 already fit. The message is in the bar at the bottom, where the number of selected test cases was, and it stays until you dismiss it. |
| 6 | Look at the list without reloading. | All 30 have `regression`, and none has `old`. The tags `smok` and `zephyr` are still on `ZP-T1`. |
| 7 | Open `ZP-T1`. | It is still at version 1. |
| 8 | Select the same 30 and make the same change again. | You are told that nothing changed, because all 30 already fit. |

## UAT-S03-11 A bulk change does all or nothing, and only what was selected

**Role:** QA engineer (Mia) and QA lead (Leo). **Priority:** high. **Covers:** AC11.
**In place first:** case 10 passed. Mia and Leo are signed in, each in their own window, on the Old Shop list.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, select `ZP-T10` and `ZP-T11`. Then search for `account`. | 9 test cases are shown, `ZP-T31` to `ZP-T39`. The selection is cleared, so nothing you cannot see is still selected. |
| 2 | Select all 9. As Leo, archive `ZP-T39`. | Leo sees that it is archived. Mia still has 9 selected. |
| 3 | As Mia, add the tag `accounts` to the selected ones. | You are told that nothing was changed and why. The message names `ZP-T39` and says that only the other 8 will change. The box and the bar both say 8. |
| 4 | Reload the list and search for `account`. | 8 test cases are shown. None has the tag `accounts`. |
| 5 | Select all 8 and add the tag `accounts`. | You are told that 8 test cases were changed. |
| 6 | Select 1 test case and open the bulk change, but choose no tag to add or remove. Try to apply it. | You cannot, or you are told to choose a tag. |
| 7 | Cancel the selection. | Nothing is selected, and the bar for the bulk change is gone. |
| 8 | Open Big Shop and select everything that can be selected at once. | It is clear that this is 50 test cases, those on the page, and not all of the 2,000 or so. |

## UAT-S03-12 A QA lead corrects a misspelled tag

**Role:** QA lead (Leo). **Priority:** high. **Covers:** AC12.
**In place first:** case 11 passed. Signed in as Leo in Old Shop.

| # | Step | Expected result |
|---|---|---|
| 1 | Find the page with all the tags of the project. | It is in the project menu. It lists `accounts`, `old`, `regression`, `smok`, `tmp` and `zephyr` by name, each with its number of test cases. |
| 2 | Read the numbers. | `smok` has 6, `regression` 30, `old` 0 and `tmp` 0. |
| 3 | Follow the link of `smok`. | The list opens with that filter, and shows `ZP-T1` to `ZP-T6`. |
| 4 | Go back and rename `smok` to `regression`. | You are told that this name exists already. Nothing changed, and you can go on typing. |
| 5 | Change the name to nothing and try to save. | You are told that a name is needed. |
| 6 | Change the name to `Smoke Test` and save. | The tag is now `smoke test`, still with 6 test cases. `smok` is gone. |
| 7 | Follow the link of `smoke test`, and open `ZP-T1`. | The list shows the same six. `ZP-T1` has `smoke test`, and is still at version 1. |
| 8 | Start renaming `tmp`, then cancel. | It is still called `tmp`. |
| 9 | Create a tag named `release 5` on the tags page. Then try to create it again. | It is listed with 0 test cases. The second time you are told that it exists already. |

## UAT-S03-13 A QA lead deletes tags that nobody needs, without losing a test case

**Role:** QA lead (Leo). **Priority:** high. **Covers:** AC13.
**In place first:** case 12 passed. `ZP-T39` and `ZP-T40` are archived. Signed in as Leo, on the tags page of Old Shop.

| # | Step | Expected result |
|---|---|---|
| 1 | Start deleting `tmp`, which no test case has, then cancel. | You are asked to confirm, and the question names `tmp`. After you cancel, it is still there. |
| 2 | Delete `tmp` and confirm. Do the same with `old`. | Both are gone from the page. |
| 3 | Start deleting `zephyr`. | Before anything happens, you are told that "12 cases have this tag". It is clear that the tag will be removed from them, and that the test cases stay. |
| 4 | Cancel. | `zephyr` is still there with its number of test cases. |
| 5 | Delete `zephyr` and confirm. | It is gone from the page. |
| 6 | Go to the list, without filters. | It says 38 in total. No test case was deleted, and none has the tag `zephyr`. |
| 7 | Open the archived test cases. | `ZP-T39` and `ZP-T40` are there, without the tag `zephyr`. |
| 8 | Open `ZP-T1`. | It still has `regression` and `smoke test`, at version 1. |
| 9 | Open the address of the list with `?tag=zephyr` at the end, as in an old bookmark. | It says "No cases match". There is no error. |

## UAT-S03-14 Two people change the tags of the same test case

**Role:** QA engineer (Mia) and QA lead (Leo). **Priority:** high. **Covers:** AC10, and the warning about another person's change from S02.
**In place first:** `TC-9` in Web Shop is at version 1 without tags. Mia and Leo are signed in, each in their own window.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia and as Leo, start editing `TC-9`. As Leo, add the tag `discount` and save. | Leo sees the tag, still at version 1. |
| 2 | As Mia, change the title to `Apply an expired discount code` and save. | You are told that Leo changed it, and that the tags changed. Your title is still in the form. |
| 3 | Choose "Replace with mine". | It is at version 2 with your title. Leo's tag `discount` is still there, because you did not touch the tags. |
| 4 | As Mia and as Leo, start editing it again. As Leo, add the tag `checkout` and save. | It has `checkout` and `discount`. |
| 5 | As Mia, add the tag `promo` and save. | You are told that Leo changed it. You see both lists: `checkout` and `discount` from Leo, `discount` and `promo` from you. |
| 6 | Read the message as someone who sees it for the first time. | Before you choose, it is clear that Leo's `checkout` will be lost if you go on. |
| 7 | Choose "Replace with mine". | It has `discount` and `promo`, still at version 2. |
| 8 | As Leo, start editing it and change the title to `Apply an old discount code`. As Mia, add the tag `checkout` to `TC-9` from the list, with the bulk change. As Leo, save. | Leo is told that Mia changed it. |
| 9 | As Leo, choose "Replace with mine". | It is at version 3 with Leo's title and the tags `checkout`, `discount` and `promo`. |

## UAT-S03-15 A tag is renamed or deleted while someone edits a test case that has it

**Role:** QA engineer (Mia) and QA lead (Leo). **Priority:** high. **Covers:** AC12, AC13.
**In place first:** `TC-4` and `TC-6` in Web Shop have the tag `account`. `TC-6` is at version 1. Mia and Leo are signed in, each in their own window.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, start editing `TC-6` and change the title to `Reset a lost password`. | The form shows the tag `account`. |
| 2 | As Leo, rename the tag `account` to `sign-in`. | `sign-in` has 2 test cases. |
| 3 | As Mia, save. | You are told that Leo changed this test case. Your title is still in the form. |
| 4 | Choose "Replace with mine". | It is at version 2 with your title and the tag `sign-in`. |
| 5 | As Leo, reload the tags page. | `account` did not come back. |
| 6 | As Mia, start editing `TC-6` and change the title to `Reset a lost password by email`. As Leo, delete `sign-in` and confirm that 2 test cases have it. | The tag is gone. |
| 7 | As Mia, save, and choose "Replace with mine". | You are first told that Leo changed it. Then it is at version 3 with your title and no tags. |
| 8 | As Leo, reload the tags page. | `sign-in` did not come back. |
| 9 | As Mia, filter the list by `promo`. As Leo, rename `promo` to `offers`. As Mia, reload. | It says "No cases match", with a way to clear the filter. There is no error. |

## UAT-S03-16 Everyone can find test cases, but only the right people change tags

**Role:** viewer (Sam), QA engineer (Mia), then admin (Ana). **Priority:** high. **Covers:** AC14.
**In place first:** case 15 passed. Signed in as Sam in Web Shop.

| # | Step | Expected result |
|---|---|---|
| 1 | Search for `saved card`, and filter by the tag `smoke`. | `TC-1` is shown with its tags. |
| 2 | Open quick search, search for `invoice` and open the result. | `TC-7` opens with its tags. There is no way to change them. |
| 3 | Look at the list for a way to select test cases or to change tags. | There is none. |
| 4 | Open the tags page. | Sam can read the tags with their numbers and follow the links. There is no way to create, rename or delete a tag. |
| 5 | Sign in as Mia and open the tags page. | She can create a tag. There is no way to rename or delete one, and nothing looks broken because of that. |
| 6 | Create the tag `mobile web`. | It is listed with 0 test cases. |
| 7 | Sign in as Ana and open the tags page. Rename `mobile web` to `phone`, then delete it. | Both work. |
| 8 | Open the members page and read what the roles can do. | It says who can tag test cases, and who can rename and delete tags. It matches what you saw. |

## UAT-S03-17 Search and tags never show another team's work

**Role:** admin of another project (Otto), then someone in both projects (Ana). **Priority:** high. **Covers:** AC15.
**In place first:** copy the address of the Web Shop list filtered by the tag `payments`, and the address of its tags page.

| # | Step | Expected result |
|---|---|---|
| 1 | Sign in as Otto and open both addresses. | Both say "Project not found". No title, tag or name from Web Shop is shown. |
| 2 | Open Mobile App and search for `saved card`. | Only "Pay with a saved card in the app" is found. |
| 3 | Search with quick search for `invoice`. | "No cases match". |
| 4 | Open the tags page. | It lists `offline` and `smoke`, each with 1 test case. |
| 5 | Edit `TC-1` and type `pay` in the tags field. | `payments` from Web Shop is not offered. |
| 6 | Rename `smoke` to `quick`. | It works. |
| 7 | Sign in as Ana and open the tags page of Web Shop. | Web Shop still has `smoke` with the same test cases as before. |
| 8 | Filter the list of Web Shop by `smoke`, then switch to Mobile App with the project switcher. | You see the list of Mobile App without the filter from Web Shop. |

## UAT-S03-18 A script gets the same answers and limits as the screens

**Role:** a script using the rights of Mia, Leo, Sam, Otto and a token. **Priority:** high. **Covers:** AC5, AC6, AC11, AC12, AC13, AC14, AC15.
**In place first:** case 17 passed. As Ana, create a Web Shop token named `ci-lead` with the role QA lead. For the people, get a bearer token with `POST /api/v1/auth/login`. `GET /api/v1/projects` gives the project IDs. As Mia, create the test case `Script example` in Web Shop and archive it. Below, its key is `<archived>`.

The addresses start with `/api/v1/projects/<Web Shop id>`. The IDs of tags come from `GET /tags`.

| # | Step | Expected result |
|---|---|---|
| 1 | [Request] As Sam, send `GET /test-cases/search?q=saved%20card` and `GET /tags`. | `200` for both. The first gives the same test cases in the same order as the screen. The tags come by name, with a `case_count`. |
| 2 | [Request] As Sam, send `POST /tags` with a name, `POST /test-cases/bulk-tags` for `TC-2`, `PATCH /test-cases/TC-2` with its revision and new `tags`, and `PATCH` and `DELETE` for the tag `smoke`. | `403` for all five. |
| 3 | [Request] As Mia, send `PATCH` and `DELETE` for the tag `smoke`. | `403` for both. |
| 4 | [Request] As Mia, create the tag `script` with `POST /tags`. With the `ci-lead` token, send `DELETE` for it. | `201`, then `403`, although a person with the role QA lead can delete it. |
| 5 | [Request] As Mia, send `POST /tags` with the name `SMOKE`. As Leo, rename `script` to `smoke`. | `409` with the code `conflict` for both. |
| 6 | [Request] As Leo, send `DELETE` for `payments`, without anything else. | `409` with the code `conflict`, and a message that says how many test cases have the tag. |
| 7 | [Request] As Mia, send a bulk change that adds `script` to `TC-2` and `TC-999`. Then send one for `TC-2` and `<archived>`. | `404` with the code `not_found`, then `409` with the code `conflict`. |
| 8 | Look at `TC-2` on the screen, as Mia. | It has only the tag `smoke`. Neither request changed it. |
| 9 | [Request] As Mia, send `GET /test-cases/search` with `priority=urgent`, then with `sort=relevance` and no `q`. | `422` with the code `validation_error` for both, and messages that say what is wrong. |
| 10 | [Request] As Mia, send `GET /test-cases/search?limit=2`. Use its `next_cursor` once with the same address, and once with `priority=high` added. | The first gives the next two test cases. The second gives `422`. |
| 11 | [Request] As Otto, send every request from steps 1 and 2. | `404` with "Project not found." for all of them. |

## UAT-S03-19 An AI agent finds test cases and tags them for the team

**Role:** an AI agent, then QA engineer (Mia). **Priority:** high. **Covers:** AC1, AC3, AC4, AC6, AC17.
**In place first:** case 18 passed. As Ana, create tokens for an AI agent named `claude` with the role QA engineer, one in Web Shop and one in Big Shop.

Steps marked [Request] go to `/mcp`, through an AI agent or any MCP client. They use the Web Shop token, except step 6.

| # | Step | Expected result |
|---|---|---|
| 1 | [Request] List the tools, and read the description of `search_test_cases` without other help. | There are exactly five tools: the four from S02 and `search_test_cases`. The description says how to search by words, tags and other filters, and how to get the next page. |
| 2 | [Request] Search for `tc-1`, then for `pay wiht a savd card`. | `TC-1` is first for the key, and it is found with the typing mistakes. |
| 3 | [Request] Search for the tags `smoke` and `payments`, once with `all` and once with `any`. | With `all`, every result has both tags. With `any`, `TC-1`, `TC-2` and `TC-3` are among the results. |
| 4 | [Request] Search for `card`, and send the same search to the API with `GET /test-cases/search?q=card`. | The same test cases in the same order. |
| 5 | [Request] Read the resource `tms://web-shop/tags`. | The same tags and numbers as on the tags page. |
| 6 | [Request] With the Big Shop token, search for the tag `nightly` with a limit of 50, and read page after page. | 126 test cases on three pages, each exactly once. |
| 7 | [Request] Create a test case with the title `Pay in two parts` and the tags `Payments` and `agent made`. | The answer has a key and the tags `agent made` and `payments`, in small letters. |
| 8 | [Request] Read `TC-12`. Then update it with its revision and the tag `agent made`, and nothing else. | It is accepted, without a new version. |
| 9 | As Mia, filter the list by `agent made`. | Both test cases are shown. |
| 10 | Open `TC-12`. | It has the tag, at version 1. The last change is by the agent `claude`. |

## UAT-S03-20 An AI agent stays inside its project and its rights

**Role:** an AI agent, then QA engineer (Mia). **Priority:** high. **Covers:** AC14, AC15, AC17.
**In place first:** case 19 passed. As Ana, create a Web Shop token for an AI agent, named `reader`, with the role viewer. As Otto, create a Mobile App token for an AI agent.

| # | Step | Expected result |
|---|---|---|
| 1 | [Request] With the `reader` token, search for `card` and read `tms://web-shop/tags`. | Both work. |
| 2 | [Request] With the `reader` token, read `TC-2` and update its tags. | Reading works. The update is refused. |
| 3 | [Request] With the Mobile App token, read `tms://web-shop/tags`. | "Not found". The answer does not reveal that Web Shop exists. |
| 4 | [Request] With the same token, read `tms://no-such-shop/tags`. | The same answer as in step 3. |
| 5 | [Request] With the same token, search for `card`. | Only the test case of Mobile App. |
| 6 | [Request] With the `claude` token of Web Shop, search with a misspelled argument, `tagz`. | It is refused, and the message names `tagz`. The agent does not get the whole list as if no filter was sent. |
| 7 | [Request] With the `claude` token, look for a tool that renames or deletes a tag. | There is none. |
| 8 | As Mia, look at `TC-2`. | Its tags are unchanged. |

## UAT-S03-21 An admin can find out who changed which tags

**Role:** QA engineer (Mia), an AI agent, QA lead (Leo), then someone with access to the database. **Priority:** medium. **Covers:** AC16.
**In place first:** case 20 passed. `TC-2`, `TC-3` and `TC-8` in Web Shop do not have the tag `audit one`. No screen shows the audit log, so the last steps look in the test database. Note the number of the newest row in `audit_logs`.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, select `TC-2`, `TC-3` and `TC-8` in the list and add the new tag `audit one`. | 3 test cases were changed. |
| 2 | Do exactly the same again. | Nothing was changed, because all 3 already fit. |
| 3 | [Request] With the `claude` token, add the tag `audit two` to `TC-8` and keep its other tags. | It is accepted. |
| 4 | As Leo, rename `audit one` to `audit three`. Then delete `audit three` and confirm. | It is gone from the three test cases. |
| 5 | [Database] Read the rows in `audit_logs` that are newer than the one you noted, from step 1. | One row for the new tag and one for each of the three test cases, all with `actor_ref` `user:<Mia's id>`. Step 2 left no row. |
| 6 | [Database] Read the rows from step 3. | One for the new tag `audit two` and one for `TC-8`, both with `agent:claude`. |
| 7 | [Database] Read the rows from step 4. | One for renaming the tag and one for deleting it, and rows for each of the three test cases. All have `user:<Leo's id>`. |

## UAT-S03-22 A tester finds and tags a test case on a phone

**Role:** QA engineer (Mia), then QA lead (Leo). **Priority:** medium. **Covers:** AC9, AC10, screens.
**In place first:** signed in as Mia in Web Shop, with the window at phone width (375 px).

| # | Step | Expected result |
|---|---|---|
| 1 | Open the list. | You can read the keys, titles and tags. The test cases are not pushed far down by the filters. The page itself does not scroll sideways. |
| 2 | Filter by the tag `smoke` and the priority high. | You can reach and use both filters. `TC-1` is shown, and you can see which filters are on. |
| 3 | Clear the filters. Open quick search without a keyboard shortcut. | There is a button for it on the screen. The search box fits. |
| 4 | Search for `invoice` and tap the result. | `TC-7` opens. |
| 5 | Edit it, add the tag `phone` and save. | You can type, add and remove a tag without zooming. The page shows the tag. |
| 6 | On the list, select two test cases and add the tag `phone`. | The bar for the bulk change fits and does not hide the rows for good. The message can be read. |
| 7 | Sign in as Leo and open the tags page. Rename `phone` to `mobile`, then delete it. | You can do both, and read the whole question before you confirm. |
| 8 | Set the window to 1024 px wide. Look at the list with 3 filters on, quick search and the tags page. | Everything fits, and nothing overlaps or is cut off. |

## UAT-S03-23 A person filters and tags with only the keyboard

**Role:** QA engineer (Mia). **Priority:** medium. **Covers:** AC9, AC10, screens.
**In place first:** signed in as Mia, on the Web Shop list. Do not touch the mouse.

At every step you must be able to see where the focus is.

| # | Step | Expected result |
|---|---|---|
| 1 | Go to the search field and search for `order`. | You reach the field with Tab. The focus stays in the field while the results change. |
| 2 | Filter by the tag `smoke`, then remove that filter. | You can open, choose and remove it with the keyboard. |
| 3 | Clear the filters. Select two test cases in the list, add the tag `keys only` and apply. | It works. The message says how many were changed. |
| 4 | Edit `TC-8`. In the tags field, type `keys` and pick the offered tag. | You can pick it with the arrows and Enter. Enter does not save the form by accident. |
| 5 | Remove the tag again, then add the new tag `tab key` and save. | After removing it, the focus is still near the tags. The page shows `tab key`. |
| 6 | Press `Ctrl+K`, then Tab several times. | The focus stays inside the search box. |
| 7 | Press Escape. | The focus is where it was before. |

## UAT-S03-24 A person keeps their filters and tags when the server cannot be reached

**Role:** QA engineer (Mia), then QA lead (Leo). **Priority:** medium. **Covers:** AC9, screens.
**In place first:** signed in as Mia, on the Web Shop list filtered by the tag `smoke`. You stop and start the API yourself, to stand in for the hosting service. For step 1, make the network slow with the developer tools of the browser.

| # | Step | Expected result |
|---|---|---|
| 1 | With a slow network, search for `card`. Then set the network back to normal. | While you wait, the earlier results stay visible and are marked as updating. Then the new ones replace them. |
| 2 | Stop the API and change the words to `cart`. | You are told that it did not work, and offered "Try again". It does not say "No cases match". The words and the tag are kept. |
| 3 | Start the API and try again. | The results for `cart` with the tag `smoke` appear. |
| 4 | Stop the API. Open quick search and search for `invoice`. | It says "Search failed. Try again." in the box. |
| 5 | Start the API and try again from there. | `TC-7` is found. |
| 6 | Select two test cases. Stop the API, and add the tag `offline` to them. | You are told that it did not work. The selection and the chosen tag are still there. |
| 7 | Start the API and apply it again. | You are told that 2 test cases were changed. |
| 8 | Stop the API. As Leo, open the tags page. | It offers "Try again", and does not claim that there are no tags. |
| 9 | Start the API and try again. | The tags appear. |

## UAT-S03-25 Search is fast enough with 2,000 test cases

**Role:** QA lead (Leo). **Priority:** medium. **Covers:** AC8.
**In place first:** Big Shop has about 2,000 test cases. Get a bearer token for Leo as in case 18.

| # | Step | Expected result |
|---|---|---|
| 1 | [Database] Run `ANALYZE;`. | It finishes without an error. |
| 2 | [Terminal] Send `GET /test-cases/search?q=parcel%20dam` for Big Shop six times, for example with `curl`, and measure the time of each. Leave out the first. | Each of the five answers in less than 300 ms. |
| 3 | [Terminal] Do the same with `q=refnd%20a%20damagd%20parcel%20to%20a%20gift%20crd`. | The same. |
| 4 | [Terminal] Do the same with `tags=nightly`. | The same. |
| 5 | [Terminal] Do the same with `q=flow`, which matches almost every test case. | The same. |
| 6 | As Leo, type `refund a damaged parcel` at normal speed in the search field of the list, then in quick search. | Every letter appears at once, and the results keep up. |

## UAT-S03-26 A person's session expires while they are tagging

**Role:** QA engineer (Mia). **Priority:** medium. **Covers:** AC10, and unsaved work from S02.
**In place first:** start the API with `ACCESS_TOKEN_MINUTES=1`, so a session lasts one minute. Put the old value back after this case. `TC-3` in Web Shop has the tag `payments`.

| # | Step | Expected result |
|---|---|---|
| 1 | Sign in as Mia and start editing `TC-3`. Remove `payments`, add `bank` and `slow`. Wait two minutes and save, unless the app already sent you to the sign-in page. | You are asked to sign in again, and told that your text was kept. |
| 2 | Sign in as Mia. | You are back in the editor of `TC-3`. The tags are `bank` and `slow`, and it is clear that they are not saved yet. |
| 3 | Save at once. | `TC-3` has the tags `bank` and `slow`. You are told that it was saved without a new version. |
| 4 | Go to the list and filter by `bank`. Wait two minutes, then add a word to the search. Sign in again when asked. | You are back on the Web Shop list, and the filter is still there. |

## UAT-S03-27 Signing in, projects and test cases still work as before

**Role:** project admin (Ana), QA engineer (Mia), QA lead (Leo). **Priority:** high. **Covers:** S01, S02.
**In place first:** a session has its normal length again. Signed out.

| # | Step | Expected result |
|---|---|---|
| 1 | Sign in as Ana with the password `wrong-password-1`, then with the right one. | First you are told that the email or password is wrong. Then you are signed in and see her projects, or the project page she signed out from. "Projects" in the menu lists her projects. |
| 2 | Switch from Web Shop to New Shop and back with the project switcher. | Each time you see the list of the chosen project. |
| 3 | On the members page of New Shop, add Leo as a viewer, then change his role to QA lead. | Both are saved. |
| 4 | Create a token named `regression-check` in Web Shop, then revoke it. | The token is shown once. After revoking, it is no longer an active token. |
| 5 | Sign in as Mia. In Web Shop, create a test case with the title `Regression check` and the steps `First` and `Second`. | It is saved with the next free key, at version 1, with both steps. |
| 6 | Move the second step up, and save. | It is at version 2 with `Second` first. Version 1 still shows the old order. |
| 7 | Change only the priority to high, and save. | It is still at version 2. |
| 8 | Start editing it, change the title and go to the tags page with the menu. Agree to lose the change. | You are asked first. The title is unchanged. |
| 9 | Archive it, and search for `regression check` in the list. | It is not found among the active ones. |
| 10 | Switch to the archived test cases, open it and restore it. | It is there, and after restoring you find it with the search again. |
| 11 | Create a test case with the title `Made by mistake` and the tag `smoke`. As Leo, delete it. | You are asked to confirm. It is gone, the search does not find it, and the tag `smoke` still exists. |

## UAT-S03-28 A developer tries search and tags with the sample data

**Role:** developer, then sample users. **Priority:** low. **Covers:** screens (sample data).
**In place first:** all other cases are done, because this one deletes their data. Check the database name in your copy's `.env` before you start.

| # | Step | Expected result |
|---|---|---|
| 1 | [Terminal] Run the `clear` command from `CLAUDE.md` and type the name of the database. | It says the data was deleted. |
| 2 | [Terminal] Run the `seed` command. | It says what it added, and how to sign in as the sample people. |
| 3 | Sign in as the sample QA engineer of Web shop and open the tags page. | There are about 8 tags, and they read like real work. No tag from the cases above is left. |
| 4 | Follow the link of a tag. | The list shows the test cases that have it. |
| 5 | Find a test case with an accent in its title. Search for that word without the accent. | It is found. |
| 6 | [Terminal] Run `seed` again. | Nothing is added twice. The tags have the same numbers as before. |

## UAT-S03-29 A person works on while a slow bulk change is still running

**Role:** QA engineer (Mia). **Priority:** medium. **Covers:** AC11, screens. Added on 2026-12-30 before run 02.
**In place first:** run it after case 13 and before case 28. Signed in as Mia, on the Old Shop list with the search `checkout`. `ZP-T1` to `ZP-T8` have none of the tags `slow one` to `slow four`. A small program between the UI and the API delays each bulk change by 20 seconds, to stand in for a slow server. All other requests keep their speed.

| # | Step | Expected result |
|---|---|---|
| 1 | Select `ZP-T1` and `ZP-T2`, add the tag `slow one` and apply. | You can see that it is being changed. You cannot send the same change a second time. |
| 2 | Close the box while the change is running. | You can. It is clear that closing does not stop the change. The bar says that it is running. |
| 3 | While it is running, select `ZP-T3` and `ZP-T4` instead, and try to change their tags too. | You can select them. A second change cannot start yet, and you can tell why. |
| 4 | Wait until the first change is finished. | The bar says that 2 test cases were changed. `ZP-T3` and `ZP-T4` are still selected, and the list has not moved. Only `ZP-T1` and `ZP-T2` have the tag `slow one`. |
| 5 | Add the tag `slow two` to the two that are still selected. Close the box, and search for `checkout 05` while the change is running. | The search works. The result of the change still appears in the bar. |
| 6 | Search for `checkout` again. Add the tag `slow three` to `ZP-T5` and `ZP-T6`, and close the box. Let the connection to the server break before the change is made. | The bar tells you that it did not work. You can tell which change it was about, and how to try again. |
| 7 | Use a working connection again, and make the change from step 6 once more. | It works. `ZP-T5` and `ZP-T6` have the tag `slow three`. |
| 8 | Add the tag `slow four` to `ZP-T7` and `ZP-T8`, and close the box. While it is running, open `ZP-T1`. After 20 seconds, go back to the list. | You can leave the page. `ZP-T7` and `ZP-T8` have the tag `slow four`. |

## UAT-S03-30 A person loses the right to tag while "Change tags" is open

**Role:** QA engineer (Mia), then admin (Ana). **Priority:** medium. **Covers:** AC14. Added on 2026-12-30 before run 02.
**In place first:** run it after case 16. Mia is signed in on the Web Shop list, and Ana on the members page of Web Shop, each in their own window.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, select `TC-2` and `TC-3`, open the bulk change and choose the new tag `too late`. Do not apply it yet. | The box is open. |
| 2 | As Ana, make Mia a viewer. | It is saved. |
| 3 | As Mia, apply the change. | You are told that it did not work, and that your role does not allow it. |
| 4 | Close the box, if it is still open. Click into the search field and type `card`. | Every letter appears in the field, and the list shows only test cases that match. |
| 5 | Look at the list. | You cannot select test cases any more. No test case has the tag `too late`. |
| 6 | As Ana, make Mia a QA engineer again. As Mia, reload. | Mia can select test cases again. |

## UAT-S03-31 A long error message does not hide the list in a very small window

**Role:** QA engineer (Mia). **Priority:** low. **Covers:** AC11, screens. Added on 2026-12-30 before run 02.
**In place first:** run it after case 05. The window is 320 x 568. Signed in as Mia, on the Big Shop list. Bulk changes are delayed by 30 seconds, as in case 29.

| # | Step | Expected result |
|---|---|---|
| 1 | Select `TC-1991` to `TC-1999`, so 9 in all. Add the tag `small`, apply, and close the box while it is running. | The bar says that it is running. |
| 2 | [Request] As Leo, archive `TC-1993` to `TC-1999` before the 30 seconds are over. As Mia, wait. | The bar says that nothing was changed, and why. It helps you find the 7 archived test cases. |
| 3 | Select `TC-1989` and `TC-1990`. | You can. The message and the new selection can both be read. |
| 4 | Without the mouse, press Tab from there through the next five test cases. | At every step you can see what has the focus. The bar does not cover it. |
| 5 | Dismiss the message, and add the tag `small` to the two selected ones. | You are told that 2 test cases were changed. |
