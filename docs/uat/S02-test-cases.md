# UAT test cases: S02 Test cases and versions

These cases follow whole tasks through the screens, as the people who will use the TMS. They were written on 2026-12-29 from `docs/specs/S02-test-cases.md` and `docs/slices.md`, before the app was opened. They were updated on the same day, also before the app was opened, for "Changed during the build" in the spec and for questions that were settled since. After run 01 they were updated again, before the fixed app was opened, for the fixes of its problems P1 to P3. After run 02 they were updated once more, before the next version was opened, for the fixes of P6 and P7 and for further changes to the message about another person's change. Results are recorded in `docs/uat/runs/`.

Steps say what the person wants to do, not which button to press. If a tester cannot find the way from the screen alone, that is a finding.

"Case" can mean two things here. A **UAT case** is a test in this document. A **test case** is what the people in it write in the TMS.

## Before you start

- Use a separate, empty database and your own copy of the app on localhost. `CLAUDE.md` has the commands for a second copy, under "In a worktree". Create the superadmin with the command there.
- Create the people and projects below before UAT case 01. You may do this with requests or a script, because S01 already tested those screens.
- Run the cases in order. Later ones use the test cases made in earlier ones, and the expected keys, such as `TC-5`, depend on that. If you skip or repeat a case, expect the next free number instead, and note it in the run.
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

| Person | Email | Web Shop | Mobile App | Big Shop |
|---|---|---|---|---|
| Ana Ruiz | ana.ruiz@example.com | Admin | Viewer | Admin |
| Leo Park | leo.park@example.com | QA lead | none | QA lead |
| Mia Stone | mia.stone@example.com | QA engineer | none | QA engineer |
| Sam Reed | sam.reed@example.com | Viewer | none | none |
| Otto Berg | otto.berg@example.com | none | Admin | none |

### Projects

| Name | Short name | Test cases at the start |
|---|---|---|
| Web Shop | `web-shop` | none |
| Mobile App | `mobile-app` | none |
| Big Shop | `big-shop` | none. UAT case 17 fills it. |

### Acceptance points

| ID | Point in the spec | Cases |
|---|---|---|
| AC1 | Create a test case with steps and an automatic key | 01, 02 |
| AC2 | Use your own key | 04, 14 |
| AC3 | Edit steps, also with only the keyboard | 02, 05 |
| AC4 | Mistakes are explained at the field | 03 |
| AC5 | Changed content makes a new version, old versions never change | 06, 08, 24, 26 |
| AC6 | Priority, kind and status make no new version, and an empty save writes nothing | 07, 09, 24, 27, 29 |
| AC7 | Version history | 06, 08, 15 |
| AC8 | No silent overwrite | 08, 09, 14, 16, 26, 27, 28, 31, 32 |
| AC9 | Archive and restore | 09, 10, 14, 29, 32 |
| AC10 | Delete | 11, 14, 29, 32 |
| AC11 | Roles | 11, 12, 14 |
| AC12 | Isolation | 04, 13, 14 |
| AC13 | Audit | 24 |
| AC14 | AI agents | 15, 16 |
| AC15 | Long lists | 17, 21, 30 |
| AC16 | Unsaved work | 18, 19, 20, 28 |
| AC17 | Clear format messages | 23 |
| Screens | Empty, loading and error states, phone width, plain text, sample data | 01, 10, 13, 21, 22, 25, 29, 30 |

**Left out, because a person cannot see them:**

- The part of AC15 about reading the list with a fixed number of queries.
- The part of AC13 about writing the audit row in the same transaction.
- The automatic accessibility checks. UAT case 05 covers working with only the keyboard.

`slice-verifier` covers these.

---

## UAT-S02-01 A QA engineer writes the project's first test case

**Role:** QA engineer (Mia). **Priority:** high. **Covers:** AC1, screens.
**In place first:** Web Shop has no test cases. Signed out.

| # | Step | Expected result |
|---|---|---|
| 1 | Sign in as Mia and open Web Shop. | The project opens on "Test cases", which is the first item in the project menu. |
| 2 | Read the page. | It says there are no test cases, explains what a test case is, and offers a way to create one. |
| 3 | Start a new test case. | An empty form opens, with one empty step. Priority is medium, kind is manual and status is draft. |
| 4 | Read what the form says about the key. | It is clear that you can leave the key empty, and what a key looks like. |
| 5 | Leave the key empty. Enter the title `Pay with a saved card` and the preconditions `The customer has one saved card.` | The text appears as typed. |
| 6 | Enter three steps. 1: action `Open the cart`, expected `The total is shown`. 2: action `Choose the saved card`, test data `Card ending 4242`, expected `The card is selected`. 3: action `Pay`, expected `The order number is shown`. | The steps are numbered 1, 2 and 3. |
| 7 | Save. | You are on the page of the new test case. It shows the key `TC-1`, version 1, the preconditions and the three steps in that order. |
| 8 | Go back to the list. | It shows `TC-1` with its title, priority, kind, status, version and last change. |

## UAT-S02-02 A QA engineer writes a long, realistic test case and fixes it along the way

**Role:** QA engineer (Mia). **Priority:** high. **Covers:** AC1, AC3.
**In place first:** case 01 passed. Signed in as Mia in Web Shop.

This is the finished test case:

| Step | Action | Test data | Expected result |
|---|---|---|---|
| 1 | Open the shop in a private window | | The home page opens and nobody is signed in |
| 2 | Search for the product | Blue mug | Blue mug is listed at 12.50 |
| 3 | Add two mugs to the cart | Quantity 2 | The cart icon shows 2 |
| 4 | Open the cart | | The total is 25.00 |
| 5 | Choose to check out as a guest | | The delivery form opens and no password is asked for |
| 6 | Enter the delivery address | Jo Field, 1 Mill Lane, Leeds | Standard delivery costs 3.95 |
| 7 | Choose to pay by card | | The card form opens |
| 8 | Enter the test card and pay | Card ending 4242 | A payment message appears, then the confirmation page |
| 9 | Check the confirmation | | An order number is shown, and the total is 28.95 |

| # | Step | Expected result |
|---|---|---|
| 1 | Start a new test case. Title `Check out as a guest and pay by card`, preconditions `Blue mug is in stock.` on the first line and `The shop is in test mode.` on the second. Priority high. | The form shows what you entered. |
| 2 | Enter steps 1, 2, 4, 5, 6 and 7 from the table. Leave out step 3, as if you forgot it. | You have six steps, numbered 1 to 6. |
| 3 | Add step 9 and then step 8, in that wrong order. | You have eight steps, numbered 1 to 8. |
| 4 | Insert the missing step "Add two mugs to the cart" below "Search for the product". | It is step 3. The steps below it moved down, with their text unchanged, and the numbers run from 1 to 9. |
| 5 | Move "Enter the test card and pay" up one place. | It is step 8, and "Check the confirmation" is step 9. |
| 6 | Double-click the control that adds a step, as people do out of habit. Enter the action `Clear the browser`, then decide against that step and remove it. | The double click adds one step, not two. After removing it, the other nine are unchanged. |
| 7 | Save. | The page opens at the top, so you see `TC-2`, version 1 and priority high without scrolling. |
| 8 | Compare the steps with the table above. | All nine match, in the same order, with test data and expected results next to the right action. |
| 9 | Read the preconditions. | They are on two lines, as typed. |

## UAT-S02-03 A person corrects mistakes in the form without losing anything

**Role:** QA engineer (Mia). **Priority:** high. **Covers:** AC4.
**In place first:** case 02 passed. Signed in as Mia, on the form for a new test case.

In steps 1 to 6, the message is in plain words under the field it is about, the cursor goes to that field, and what you typed is kept.

| # | Step | Expected result |
|---|---|---|
| 1 | Save the form without entering anything. | A message says a title is needed. |
| 2 | Enter three spaces as the title and save. | The same message. |
| 3 | Enter the title `Sign in with a wrong password` and the key `login test`. Save. | A message says how a key should look, with an example. |
| 4 | Change the key to `LOGIN`, with no number, and save. | The same kind of message. |
| 5 | Clear the key. Enter the first step with the action `Enter a wrong password`. Add a second step with only the expected result `A message is shown`. Save. | A message under the action of the second step says an action is needed. The first step has no message. |
| 6 | Enter the action `Press Sign in` in the second step. Replace the title with a text of more than 200 characters, and save. | You are told that a title can have up to 200 characters, or you cannot type more than that and can see why. |
| 7 | Put the title back to `Sign in with a wrong password`. Add a third step, leave it completely empty, and save. | The test case is saved as `TC-3` with two steps. The empty step is not there. |
| 8 | Go to the list. | It shows `TC-1`, `TC-2` and `TC-3`. The failed attempts created nothing. |

## UAT-S02-04 A QA engineer moves test cases over from Zephyr and keeps their keys

**Role:** QA engineer (Mia), then an admin of another project (Otto). **Priority:** high. **Covers:** AC2, AC12.
**In place first:** case 03 passed. Signed in as Mia in Web Shop. The keys come from the old tool.

| # | Step | Expected result |
|---|---|---|
| 1 | Create a test case with the key `SHOP-T101`, the title `Use a gift card` and one step with the action `Enter the gift card code`. | It is saved as `SHOP-T101`. |
| 2 | Create one with the key `shop-101`, in small letters, and the title `Change the delivery address`. | It is saved as `SHOP-101`. |
| 3 | By mistake, enter the key `SHOP-101` again for a new test case with the title `Cancel an order` and one step with the action `Open the order`. Save. | A message under the key says it is already used. The title and step are still in the form. |
| 4 | Change the key to `SHOP-102` and save. | It is saved as `SHOP-102`. |
| 5 | Look for a way to change the key of `SHOP-102`. | A key cannot be changed, and the screen makes that clear. |
| 6 | Create one with the key `TC-4` and the title `Print an invoice`. | It is saved as `TC-4`. |
| 7 | Create one with the title `Apply a discount code` and no key. | It is saved as `TC-5`. The number that was taken by hand is skipped. |
| 8 | Sign in as Otto and open Mobile App. Create a test case with the key `SHOP-101` and the title `Open the app offline`. | It is saved. The same key in Web Shop does not matter, and Otto is told nothing about it. |
| 9 | Create one with the title `Turn on notifications` and no key. | It is saved as `TC-1`. |

## UAT-S02-05 A person writes a test case with only the keyboard

**Role:** QA engineer (Mia). **Priority:** high. **Covers:** AC3.
**In place first:** case 04 passed. Signed in as Mia, on the Web Shop list. Do not touch the mouse.

At every step you must be able to see where the focus is, without searching for it from the top of the page.

| # | Step | Expected result |
|---|---|---|
| 1 | Open the form for a new test case. | You can reach it with the Tab and Enter keys. |
| 2 | Enter the title `Sort the search results` and, in the first step, the action `Search for mug`. | You reach each field with Tab, in the order it is read. |
| 3 | Add a step at the end. | The new step is number 2, and you can type its action at once or after one Tab. |
| 4 | Enter the action `Sort by price`. Then go back to step 1 and insert a step below it. | The new step is number 2, and "Sort by price" is number 3. The focus is in the new step. |
| 5 | Enter the action `Open the sort menu`. Move this step down. | It is step 3. The focus is still on that step, so you can move it again. |
| 6 | Move it up again. | It is step 2, and the focus is still on it. |
| 7 | Add a last step with the action `Extra`, and remove it. | Three steps are left, numbered 1, 2 and 3. The focus is on a nearby step or on the control to add one. |
| 8 | Try to move the first step up. | Nothing breaks. It is clear that it is already the first. |
| 9 | Save. | The page shows `TC-6` with the steps "Search for mug", "Open the sort menu" and "Sort by price". It opens at the top. |
| 10 | Press Tab. | The focus is near the top of the page, and you can see where it is. |

## UAT-S02-06 The team corrects a test case later and finds out what changed

**Role:** QA engineer (Mia), then QA lead (Leo). **Priority:** high. **Covers:** AC5, AC7.
**In place first:** case 05 passed. Signed in as Mia. You do not have to wait a week.

| # | Step | Expected result |
|---|---|---|
| 1 | Open `TC-2` and start editing it. | The form shows everything saved earlier: title, preconditions, priority and nine steps. |
| 2 | In step 6, change the expected result to `Standard delivery costs 4.95`. | Only that field changes. |
| 3 | Insert a step below step 8, with the action `Confirm the payment in the bank's window`, the test data `Code 1234` and the expected result `The window closes`. | It is step 9. "Check the confirmation" is step 10. |
| 4 | In step 10, change the total to `29.95`, and save. | The page shows version 2, with ten steps and the new prices. |
| 5 | Sign in as Leo. Open `TC-2`, change the title to `Check out as a guest with bank confirmation`, and save. | The page shows version 3 with the new title. |
| 6 | Read the version history. | It lists versions 3, 2 and 1, newest first. Version 3 is by Leo, and versions 2 and 1 are by Mia, each with a time. |
| 7 | Open version 1. | It shows the old title, the preconditions on two lines, and nine steps with the prices 3.95 and 28.95. A notice says it is not the current version. |
| 8 | Look for a way to edit this page. | There is none. |
| 9 | Go to version 2 and compare it with version 1. | You can find all three changes from steps 2 to 4 by reading both versions. |
| 10 | Use the link to the current version. | `TC-2` is shown at version 3, unchanged. |

There is no screen in this slice that compares two versions. That comes in S05.

## UAT-S02-07 A QA engineer changes the priority without making a new version

**Role:** QA engineer (Mia). **Priority:** high. **Covers:** AC6.
**In place first:** case 06 passed. Signed in as Mia, on `TC-2` at version 3.

| # | Step | Expected result |
|---|---|---|
| 1 | Change the priority to critical, the kind to automated and the status to active. Save. | All three show the new value. You are told that only these details were saved. The version is still 3, and the history still lists three versions. |
| 2 | Read who made the last change, and when. | It says Mia, just now. |
| 3 | Wait two minutes. Start editing `TC-2` and save without changing anything. | You are told that nothing was changed. The version is still 3, and the time of the last change is the same as in step 2. |
| 4 | Look at `TC-2` in the list. | It shows critical, automated, active and version 3. The message from step 3 is gone. |
| 5 | Edit `TC-2`, add the line `The customer has no account.` to the preconditions and save. | You are told that a new version was saved. The page opens at the top and shows version 4. |

## UAT-S02-08 Two people edit the same test case, and nobody's work is lost

**Role:** QA engineer (Mia) and QA lead (Leo). **Priority:** high. **Covers:** AC5, AC7, AC8.
**In place first:** case 07 passed. `TC-1` is at version 1. Mia and Leo are signed in, each in their own window.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, start editing `TC-1`. As Leo, do the same. | Both see the form with the same text. |
| 2 | As Leo, change the expected result of step 1 to `The total and the tax are shown` and the priority to high, and save. | `TC-1` is at version 2, with priority high. |
| 3 | As Mia, change the title to `Pay with a saved card in two clicks` and add a step 4 with the action `Open the confirmation email`. Save. | You are told that Leo changed this test case. Your title and step 4 are still in the form. |
| 4 | As Leo, reload `TC-1`. | Leo's change is still there, at version 2. Nothing from Mia was saved. |
| 5 | As Mia, open the latest version from the message. | It opens in a new tab and shows Leo's change. The form in the first tab still has your text. |
| 6 | In the first tab, read what "Replace with mine" does. | Before you choose it, it is clear that your text becomes the current version and that Leo's stays in the history. |
| 7 | Choose "Replace with mine". | `TC-1` is at version 3, with Mia's title and four steps. The expected result of step 1 is `The total is shown`, as in Mia's form. |
| 8 | Look at the priority of `TC-1`. Mia never touched it. | It is still high, as Leo set it. Before step 7, nothing suggested that it would be lost. |
| 9 | Open version 2 from the history. | It is by Leo and shows `The total and the tax are shown`. |

## UAT-S02-09 A person is also warned when only the priority changed, or the test case was archived

**Role:** QA engineer (Mia) and QA lead (Leo). **Priority:** medium. **Covers:** AC6, AC8, AC9.
**In place first:** case 08 passed. `TC-5` is at version 1 with priority medium. Mia and Leo are signed in, each in their own window.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, start editing `TC-5`. As Leo, change its priority to critical and save. | Leo sees critical, still at version 1. |
| 2 | As Mia, change the status to active and save. | You are told that Leo changed this test case. The status you chose is still in the form. |
| 3 | As Mia, decide to keep Leo's change, and leave the form without saving. | You are asked first, because you have unsaved changes. After you agree, `TC-5` shows critical, draft and version 1. |
| 4 | As Mia, start editing `TC-5` again and change the title to `Apply an expired discount code`. As Leo, archive `TC-5`. | Leo sees that `TC-5` is archived. |
| 5 | As Mia, save. | Nothing is saved. You are told why, and the title you typed is still in the form. |
| 6 | As Leo, restore `TC-5`, then change its kind to automated and save. | It is back in the default list with its old title, critical and automated, at version 1. |
| 7 | As Mia, go on from the message and save your title. If you are told that Leo changed the test case, choose "Replace with mine". | `TC-5` is at version 2 with your title. The priority is still critical and the kind automated, because you changed neither. |

## UAT-S02-10 A QA engineer retires a test case and brings it back

**Role:** QA engineer (Mia). **Priority:** high. **Covers:** AC9, screens.
**In place first:** case 09 passed. `TC-1` is at version 3. Nothing in Web Shop is archived. Signed in as Mia.

| # | Step | Expected result |
|---|---|---|
| 1 | Open the archived test cases. | It says there are none. |
| 2 | Open `TC-1` and archive it. | It is clear that `TC-1` is archived, and that you can restore it. |
| 3 | Go to the list. | `TC-1` is not in it, and the total is one lower. |
| 4 | Switch to the archived test cases, then reload the page. | `TC-1` is listed. After the reload you still see the archived ones. |
| 5 | Open `TC-1` from there. | It shows the same key, steps and three versions. Version 1 opens. |
| 6 | Look for a way to edit it, then open the address of its edit page (the address of the page with `/edit` at the end). | You cannot edit. The page says it is archived and offers to restore it. |
| 7 | Restore it. | `TC-1` can be edited again. |
| 8 | Go to the list. | `TC-1` is back, still at version 3. It is not under the archived ones. |

## UAT-S02-11 The QA lead cleans up a test case that was created by mistake

**Role:** QA engineer (Mia), then QA lead (Leo). **Priority:** high. **Covers:** AC10, AC11.
**In place first:** case 10 passed. Signed in as Mia.

| # | Step | Expected result |
|---|---|---|
| 1 | Create a test case with the title `Aply a discount code` and no key. | It is saved as `TC-7`. It is a mistyped copy of `TC-5`. |
| 2 | Look for a way to delete it. As there is none, archive it. | Deleting is not offered to Mia. `TC-7` is archived. |
| 3 | Sign in as Leo, find `TC-7` under the archived ones, open it, start deleting it, then cancel. | You are asked to confirm. The question names `TC-7`, and says it cannot be undone. After you cancel, `TC-7` is still there. |
| 4 | Delete it and confirm. | You are back on the list. It is clear that `TC-7` is deleted, and it is neither in the list nor under the archived ones. |
| 5 | Press the browser's Back button until you reach the page of `TC-7`, or open its address. | It says "Test case not found", with a link to the list. |
| 6 | Create a test case with the title `Remove a discount code` and no key. | It is saved as `TC-8`. The number 7 is not used again. |
| 7 | Open `TC-2`, which has three versions, and look for a way to delete it. | Deleting is not offered, but archiving is. |

## UAT-S02-12 A viewer reads the test cases but cannot change them

**Role:** viewer (Sam). **Priority:** high. **Covers:** AC11.
**In place first:** case 11 passed. As Mia, archive `TC-6`. Then sign in as Sam and open Web Shop.

| # | Step | Expected result |
|---|---|---|
| 1 | Look at the list. | You can read it. There is no way to create a test case. |
| 2 | Open `TC-2`. | You can read the preconditions, the ten steps and the history. There is no way to edit, archive or delete it. |
| 3 | Open version 1 from the history. | You can read it, with the notice that it is not the current version. |
| 4 | Open the archived test cases, then `TC-6`. | You can read it. There is no way to restore it. |
| 5 | Open the address of the edit page of `TC-2`. | You are told that you cannot edit, in words that make sense to a viewer. No form is shown. |
| 6 | Open the address of the page for a new test case. | You are told that you cannot create one. No form is shown. |
| 7 | Sign in as Ana, open the members page and read what the roles can do. | It says what each role can do with test cases, and it matches what Mia, Leo and Sam could do in cases 10 to 12. |

## UAT-S02-13 A person who follows a wrong link learns nothing, and finds the way back

**Role:** admin of another project (Otto), then someone in both projects (Ana). **Priority:** high. **Covers:** AC12, screens.
**In place first:** case 12 passed. Copy the addresses of these Web Shop pages: the list, `TC-2`, version 1 of `TC-2`, and the edit page of `TC-2`.

| # | Step | Expected result |
|---|---|---|
| 1 | Sign in as Otto and open each of the four addresses. | Each says "Project not found". No key, title or name from Web Shop is shown. |
| 2 | Find the way back from there to Mobile App. | There is a way on the page. Mobile App lists only `SHOP-101` and `TC-1`. |
| 3 | Open the address of `TC-1` in Mobile App, but with `SHOP-T101`, a key that exists only in Web Shop. | It says "Test case not found", with a link to the list. |
| 4 | Do the same with `TC-999`, which exists nowhere. | Exactly the same message. |
| 5 | Sign in as Ana and open `TC-1` in Web Shop. Switch to Mobile App with the project switcher. | You see the list of Mobile App, not a test case and not an error. |
| 6 | Open `TC-1` there. | It is "Turn on notifications", not the one from Web Shop. |
| 7 | Open the address of `TC-2` in Web Shop with the key in small letters, `tc-2`. | `TC-2` opens. |

## UAT-S02-14 A script gets the same answers as the screens

**Role:** a script using the rights of Mia, Leo, Sam, Otto and Ana's tokens. **Priority:** high. **Covers:** AC2, AC8, AC9, AC10, AC11, AC12.
**In place first:** case 13 passed. `TC-6` is archived. As Ana, create a Web Shop token named `ci-lead` with the role QA lead, the highest role a token can have. For the people, get a bearer token with `POST /api/v1/auth/login`. No screen shows the project ID. `GET /api/v1/projects` gives it.

All steps are **[Request]**. The addresses start with `/api/v1/projects/<Web Shop id>/test-cases`.

| # | Step | Expected result |
|---|---|---|
| 1 | [Request] As Sam, send `GET` for the list, `/TC-2`, `/TC-2/versions` and `/TC-2/versions/1`. | `200` for all four. |
| 2 | [Request] As Sam, send `POST` with a title, `PATCH /TC-2` with its revision and a new title, `POST /TC-2/archive`, `POST /TC-6/restore` and `DELETE /TC-8`. | `403` for all five. Nothing changed on the screen. |
| 3 | [Request] As Mia, send `DELETE /TC-8`. | `403`. |
| 4 | [Request] With the `ci-lead` token, send `DELETE /TC-8`. | `403`, although a person with the role QA lead can delete it. |
| 5 | [Request] As Leo, send `DELETE /TC-2`. | `409` with the code `conflict`, and a message that suggests archiving. |
| 6 | [Request] As Mia, send `POST` with the key `SHOP-101` and a title. | `409` with the code `conflict`. |
| 7 | [Request] As Mia, send `PATCH /TC-6`, which is archived, with its current revision and a new title. | `409` with the code `conflict`. |
| 8 | [Request] As Mia, read `/TC-8`, then send `PATCH /TC-8` with that revision and the priority `high`. Send the same request again with the same revision and the priority `low`. | First `200`, then `409` with the code `stale_revision`. The priority is still high. |
| 9 | [Request] As Otto, send every request from steps 1 and 2. | `404` with "Project not found." for all of them. |
| 10 | [Request] As Leo, send `DELETE /TC-8`, then `GET /TC-8`. | `204`, then `404` with "Test case not found." |
| 11 | [Request] As Mia, send `POST` with the key `TC-8` and the title `Remove two discount codes`. Then send `PATCH /TC-8` with a new title and the last revision the deleted test case had. | `201` at version 1, then `409` with the code `stale_revision`. An edit meant for the deleted one cannot land on the new one. |

## UAT-S02-15 An AI agent writes and maintains test cases, and the team can see it was the agent

**Role:** project admin (Ana), an AI agent, then QA engineer (Mia). **Priority:** high. **Covers:** AC7, AC14.
**In place first:** case 14 passed. As Ana, create a Web Shop token for an AI agent, named `claude`, with the role QA engineer.

Steps marked [Request] go to `/mcp` with that token, through an AI agent or any MCP client.

| # | Step | Expected result |
|---|---|---|
| 1 | [Request] List the tools. | There are exactly four: `get_test_case`, `create_test_case`, `update_test_case` and `archive_test_case`. None of them deletes. |
| 2 | [Request] Read the description of `update_test_case`, without other help. | It says to read the test case first, that `steps` replaces the whole list, and what to do when the revision is old. |
| 3 | [Request] Create a test case with the title `Reset a forgotten password` and the steps `Ask for a reset link`, `Open the link` and `Choose a new password`. | The answer has the key `TC-9` and version 1. |
| 4 | [Request] Read `TC-9`, then update it with its revision, sending all three steps again and a fourth, `Sign in with the new password`. | The answer shows version 2 with four steps. |
| 5 | [Request] Read version 1 of `TC-9`. Then update `TC-9` with a misspelled field, `prioritty`. | Version 1 has three steps. The update is refused, and the message names `prioritty`. |
| 6 | Sign in as Mia and open `TC-9`. | It shows four steps. The history names the agent `claude` as the author of both versions, and it is clear that this is an AI agent and not a person. |
| 7 | Change the title to `Reset a forgotten password by email`, and save. | Version 3 is by Mia. Versions 2 and 1 are still by the agent. |
| 8 | [Request] Archive `TC-9`. | The answer says it is archived. |
| 9 | As Mia, find `TC-9` and restore it. | It is under the archived ones. After restoring, it is back in the list with three versions. |

## UAT-S02-16 An AI agent cannot overwrite a person's work, or go beyond its rights

**Role:** an AI agent and QA engineer (Mia). **Priority:** high. **Covers:** AC8, AC14.
**In place first:** case 15 passed. As Ana, create a second Web Shop token for an AI agent, named `reader`, with the role viewer. Signed in as Mia.

| # | Step | Expected result |
|---|---|---|
| 1 | [Request] With the `claude` token, read `TC-9` and keep its revision. | It is at version 3. |
| 2 | As Mia, change the preconditions of `TC-9` to `The customer has an account.` and save. | It is at version 4. |
| 3 | [Request] With the `claude` token, update the title to `Password reset`, with the revision from step 1. | It is refused, and the message tells the agent to read the test case again. |
| 4 | As Mia, reload `TC-9`. | It is still at version 4, with Mia's title and preconditions. |
| 5 | As Mia, start editing `TC-9` and change the title to `Reset a lost password`. Do not save yet. | The form shows your title. |
| 6 | [Request] With the `claude` token, read `TC-9` again and set the priority to `high`, with the new revision. | It is accepted. |
| 7 | As Mia, save. | You are told that the agent `claude` changed the test case. Your title is still in the form. |
| 8 | Choose "Replace with mine". | `TC-9` is at version 5, with your title. The priority is still high, as the agent set it. |
| 9 | [Request] With the `reader` token, read `TC-9`. Then try to create, update and archive a test case. | Reading works. The other three are refused, and nothing changed on the screen. |

## UAT-S02-17 A QA lead works through a list of 2,000 test cases

**Role:** QA lead (Leo), with QA engineer (Mia) at work at the same time. **Priority:** high. **Covers:** AC15.
**In place first:** with a script that sends requests, create 2,000 test cases in Big Shop with no key and the titles `Case 0001` to `Case 2000`, in that order. Leo and Mia are signed in, each in their own window.

| # | Step | Expected result |
|---|---|---|
| 1 | As Leo, open Big Shop. | The list appears without a long wait. It shows 50 test cases, from `Case 2000` down to `Case 1951`, and says there are 2,000 in total. |
| 2 | Load more. | The next 50 are added below, down to `Case 1901`. The first 50 stay, and you do not lose your place. |
| 3 | As Mia, create a test case with the title `Added in between`. | It is saved. |
| 4 | As Leo, load more. | The next rows are `Case 1900` to `Case 1851`. None is skipped or shown twice. |
| 5 | Load more until there is nothing left. | The list ends with `Case 0001`. Each title from `Case 0001` to `Case 2000` is there exactly once, and there is no longer a way to load more. |
| 6 | Open `Case 0001`. | It opens as quickly as one from the top of the list. |

Write down as a remark how the list feels when you go back to it from `Case 0001`, and how long it took to reach that row. The spec promises nothing about this, so it does not decide the result.

## UAT-S02-18 A person is asked before losing unsaved work

**Role:** QA engineer (Mia). **Priority:** high. **Covers:** AC16.
**In place first:** `TC-3` exists in Web Shop. Signed in as Mia.

In step 5 the browser asks the question itself, so its wording and language depend on the browser.

| # | Step | Expected result |
|---|---|---|
| 1 | Start editing `TC-3`, change nothing, and go to the list. | You are not asked anything. |
| 2 | Start editing `TC-3`, add `with capitals` to the title, and go to the members page with the menu. | You are asked first, before the page changes. |
| 3 | Choose to stay. | The form still has your title. |
| 4 | Press the browser's Back button, and choose to stay again. | You are asked. The form still has your title. |
| 5 | Reload the page, and choose to stay. | The browser asks. The form still has your title. |
| 6 | Cancel the editing, and agree to lose the changes. | `TC-3` shows its old title, at version 1. |
| 7 | Start editing `TC-3` again. | The form shows the old title, not the text you gave up. |
| 8 | Add `with capitals` to the title and save. | You are not asked anything. `TC-3` shows the new title. |

## UAT-S02-19 A person's session expires in the middle of a long edit

**Role:** QA engineer (Mia). **Priority:** high. **Covers:** AC16.
**In place first:** start the API with `ACCESS_TOKEN_MINUTES=1`, so a session lasts one minute. Leave it like that for case 20, then put the old value back. `TC-4` is at version 1.

| # | Step | Expected result |
|---|---|---|
| 1 | Sign in as Mia and start editing `TC-4`. Change the title to `Print an invoice in A4`, and enter three steps with the actions `Open the order`, `Choose Print` and `Check the page size`. Set the priority to low. Take more than two minutes. | The form shows everything you typed. |
| 2 | Save, unless the app already sent you to the sign-in page. | You are told that your session has ended, and asked to sign in again. You are told that the change was not saved, and that your text was kept. |
| 3 | Sign in as Mia with the password `wrong-password-1`. | You are told that the email or password is wrong. |
| 4 | Sign in as Mia with the right password, in the same tab. | You are back in the editor of `TC-4`. The title, the three steps in the right order and the priority are all there. It is clear that this is not saved yet. |
| 5 | Save at once. | `TC-4` is at version 2 with all your changes. You are told that a new version was saved, and the page opens at the top. |
| 6 | Start a new test case with the title `Reprint an invoice` and one step with the action `Open an old order`. Wait two minutes and save, unless the app already sent you to the sign-in page. Sign in again as Mia. | You are back on the form for a new test case, with your text. |
| 7 | Save at once, then go to the list. | `Reprint an invoice` is there exactly once. |

## UAT-S02-20 Unsaved text on a shared computer stays private

**Role:** QA engineer (Mia), then QA lead (Leo). **Priority:** high. **Covers:** AC16.
**In place first:** a session still lasts one minute, as in case 19. Everything happens in one tab.

| # | Step | Expected result |
|---|---|---|
| 1 | Sign in as Mia and start editing `TC-3`. Change the title to `Private draft of Mia`. Wait two minutes and save. | You are asked to sign in again. |
| 2 | Sign in as Leo, in the same tab. | "Private draft of Mia" is nowhere on the page. |
| 3 | As Leo, start editing `TC-3`. | The form shows the saved title. |
| 4 | Leave the form and sign out. Sign in as Mia in the same tab and start editing `TC-3`. | "Private draft of Mia" is still there for her. |
| 5 | Change the title to `Second draft of Mia`, then sign out. | You are asked about your unsaved changes before you are signed out. |
| 6 | Agree to lose them. Sign in as Mia and start editing `TC-3`. | The form shows the saved title. Both drafts are gone. |

After this case, put the old value of `ACCESS_TOKEN_MINUTES` back.

## UAT-S02-21 A person keeps their work when the server cannot be reached

**Role:** QA engineer (Mia). **Priority:** medium. **Covers:** AC15, screens.
**In place first:** case 17 passed, so Big Shop has more than 2,000 test cases. Signed in as Mia, on the Big Shop list. You stop and start the API yourself, to stand in for the hosting service.

| # | Step | Expected result |
|---|---|---|
| 1 | Stop the API and load more test cases. | You are told that it did not work, with a way to try again. The 50 rows you had are still there. |
| 2 | Start the API and try again. | The next 50 rows appear below the first 50. |
| 3 | Start a new test case with the title `Search with no results` and one step with the action `Search for xyz`. Stop the API and save. | You are told that the server cannot be reached. Your text is still in the form. |
| 4 | Start the API and save again. | It is saved once. |
| 5 | Stop the API and reload the list. | The page says that the server is starting or cannot be reached. It is not blank, and it does not claim that there are no test cases. |
| 6 | Start the API. Use the way to try again, if there is one. | The list appears. |

## UAT-S02-22 A person reads and edits a test case on a phone, with text pasted from elsewhere

**Role:** QA engineer (Mia). **Priority:** medium. **Covers:** screens.
**In place first:** signed in as Mia in Web Shop, with the window at phone width (375 px).

| # | Step | Expected result |
|---|---|---|
| 1 | Open the list and scroll through it. | You can read the keys and titles. The page itself does not scroll sideways. |
| 2 | Open `TC-2`. | You can read all ten steps, and it is clear which test data and expected result belong to each action. The page does not scroll sideways. |
| 3 | Start a new test case with the title `Show <b>bold</b> text & "quotes"`. In the first step, enter the action `Paste the text` and the test data `<script>alert(1)</script>` on the first line and `second line` on the second. | You can reach and use every field. |
| 4 | Add a second step with the action `Check the page`, and move it up and down again. | The controls are large enough to use, and do what they say. |
| 5 | Save. | The page opens at the top. The title and test data show exactly as typed, with two lines. Nothing is bold, and no message box opens. |
| 6 | Set the window to 1024 px wide and look at the list, `TC-2` and the editor. | Everything fits, and nothing overlaps or is cut off. |

## UAT-S02-23 A person learns how short names and token names must look

**Role:** superadmin, then project admin (Ana). **Priority:** medium. **Covers:** AC17.
**In place first:** signed in as the superadmin.

| # | Step | Expected result |
|---|---|---|
| 1 | Create a project with the name `Test Shop` and the short name `Web_Shop`. | Under the short name it says "Use small letters, numbers and single hyphens, such as web-shop." No project is created, and what you typed is kept. |
| 2 | Follow the message: change the short name to `test-shop` and submit. | The project is created. |
| 3 | Sign in as Ana. In Web Shop, create a token named `Gitlab CI`. | The same message is under the name. No token is created. |
| 4 | Change the name to `gitlab-ci` and submit. | The token is created. |

## UAT-S02-24 An admin can find out who did what

**Role:** QA engineer (Mia), QA lead (Leo), then someone with access to the database. **Priority:** medium. **Covers:** AC5, AC6, AC13.
**In place first:** case 16 passed. No screen shows the audit log, so the last steps look in the test database. Note the numbers of the newest row in `audit_logs` before you start.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, create a test case in Web Shop with the title `Audit example`. | It is saved. Note its key. |
| 2 | Change only its priority to high and save. | It is at version 1. |
| 3 | Start editing it again and save without changing anything. | It is still at version 1. |
| 4 | Archive it, then restore it. | After each, the page shows the new state. The message about the save is gone. It is back in the list. |
| 5 | As Leo, delete it. | It is gone, and a message says it was deleted. |
| 6 | [Database] Read the rows in `audit_logs` that are newer than the one you noted. | There are exactly five, in this order: create, update, archive, restore and delete. Saving without a change left no row. The first four have `actor_ref` `user:<Mia's id>`, and the last has `user:<Leo's id>`. |
| 7 | [Database] Read the rows for `TC-9` from cases 15 and 16. | What the agent did has `agent:claude`, and what Mia did has `user:<Mia's id>`. |
| 8 | [Database] Try to change a stored version: `UPDATE test_case_versions SET title = 'Changed' WHERE version = 1;` | The database refuses it with an error. |
| 9 | As Mia, open version 1 of `TC-2`. | It still has its first title, `Check out as a guest and pay by card`. |

## UAT-S02-25 A developer fills an empty copy with sample test cases

**Role:** developer, then a sample user. **Priority:** low. **Covers:** screens (sample data).
**In place first:** all other cases are done, because this one deletes their data. Check the database name in your copy's `.env` before you start.

| # | Step | Expected result |
|---|---|---|
| 1 | [Terminal] Run the `clear` command from `CLAUDE.md` and type the name of the database. | It says the data was deleted. |
| 2 | [Terminal] Run the `seed` command. | It says what it added, and how to sign in as the sample people. |
| 3 | Sign in as the sample QA engineer of Web shop and open that project. | It has about 12 test cases, counting the archived one. They read like real work. |
| 4 | Look for a test case with several versions, and for the archived one. | You find both. |
| 5 | Sign in as someone who can open Mobile app. | It has three test cases. `TC-1` is there and is a different one from `TC-1` in Web shop. |
| 6 | [Terminal] Run `seed` again. | Nothing is added twice. Web shop has the same number of test cases. |

## UAT-S02-26 Two people change the same priority, and one of them changes it again

**Role:** QA engineer (Mia) and QA lead (Leo). **Priority:** high. **Covers:** AC5, AC8.
**In place first:** Mia created the test case `Choose a delivery day` in Web Shop, with one step with the action `Open the calendar`. It is medium, manual and draft, at version 1. Mia and Leo are signed in, each in their own window. Run this case before case 25, which deletes the data.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia and as Leo, start editing the test case. | Both see the same form. |
| 2 | As Leo, change the priority to critical and the kind to automated. Save. | You are told that only the details were saved. It is still at version 1. |
| 3 | As Mia, change the title to `Choose a delivery date`, the priority to low and the status to active. Save. | You are told that Leo changed it. For the priority you see both values, critical from Leo and low from you. Everything you entered is still in the form. |
| 4 | Read the message as someone who sees it for the first time. | Before you choose, it is clear that low will be saved as the priority, and that Leo's automated stays. The form shows automated too. |
| 5 | Before Mia chooses anything, change it again as Leo: the priority to high and the preconditions to `A parcel is ready.` Save. | It is at version 2, high and automated. |
| 6 | As Mia, choose "Replace with mine". | Leo's second change is not overwritten without a word. You are told again that he changed it, now with high and low. |
| 7 | Choose "Replace with mine" again. | It is at version 3 with your title and no preconditions. The priority is low and the status active, as you chose. The kind is automated, as Leo chose. |
| 8 | Open version 2 from the history. | It is by Leo, with the old title and the preconditions `A parcel is ready.` |

Kind and status have only two values each. Two people who both change one of them always choose the same value, so only the priority can end in two different values.

## UAT-S02-27 Two people change different details of the same test case, and both are kept

**Role:** QA engineer (Mia) and QA lead (Leo). **Priority:** high. **Covers:** AC6, AC8.
**In place first:** Mia created the test case `Track a parcel` in Web Shop. It is medium, manual and draft, at version 1. Mia and Leo are signed in, each in their own window. Run this case before case 25.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia and as Leo, start editing the test case. | Both see the same form. |
| 2 | As Leo, change the kind to automated and the status to active. Save. | It is automated and active, still at version 1. |
| 3 | As Mia, change only the priority to high. Save. | You are told that Leo changed it. No two values are shown to choose between, because you changed different things. |
| 4 | Choose "Replace with mine". | It is high, automated and active, still at version 1. You are told that only the details were saved. |
| 5 | As Mia and as Leo, start editing it again. As Leo, change the status to draft and save. As Mia, change the status to draft as well, and the title to `Track a parcel by email`. Save. | Mia is told that Leo changed it. The status is not shown as a difference, because both chose draft. |
| 6 | As Mia, choose "Replace with mine". | It is at version 2 with your title. It is high, automated and draft. |

## UAT-S02-28 A person's session expires, and someone else changes the test case meanwhile

**Role:** QA engineer (Mia) and QA lead (Leo). **Priority:** medium. **Covers:** AC8, AC16.
**In place first:** a session lasts one minute, as in case 19. Mia created the test case `Cancel a parcel` in Web Shop. It is medium, manual and draft, at version 1. Run this case before case 25.

| # | Step | Expected result |
|---|---|---|
| 1 | Sign in as Mia and start editing it. Change the title to `Cancel a parcel on the way` and the status to active. Wait two minutes and save, unless the app already sent you to the sign-in page. | You are asked to sign in again, and told that your text was kept. |
| 2 | In another window, sign in as Leo and change the priority to critical and the kind to automated. Save. | Both are saved, at version 1. |
| 3 | In the first window, sign in as Mia. | You are back in the editor with your title and the status active. |
| 4 | Save. | You are told that Leo changed it. Nothing of his is overwritten yet. |
| 5 | Choose "Replace with mine". | It is at version 2 with your title and active. It is also critical and automated, as Leo chose. |

## UAT-S02-29 The message about a save belongs to the test case that was saved

**Role:** QA lead (Leo). **Priority:** medium. **Covers:** AC6, AC9, AC10, screens.
**In place first:** `TC-2` has ten steps. Leo created the test case `Close the account` in Web Shop, at version 1. Signed in as Leo. Run this case before case 25.

| # | Step | Expected result |
|---|---|---|
| 1 | Change the priority of `Close the account` and save. Scroll down the page and up again, and wait half a minute. | The message about the save is still there. |
| 2 | Dismiss the message. | It is gone. The rest of the page is unchanged. |
| 3 | Change the priority again and save. Open version 1 from the history, then go back to the test case with the link on that page. | The message is on neither of the two pages. |
| 4 | Change the priority again and save. Go to the list and open `TC-2`. | The message is on neither of the two pages. |
| 5 | Press the browser's Back button until you are on the page of `Close the account`. | The message does not come back. |
| 6 | Change the priority again and save. Archive the test case, then restore it. | After archiving, the page does not say that something was saved. After restoring, it does not either. |
| 7 | Change the priority again and save. Go to the members page. | The message is not there. |
| 8 | Change the priority of `Close the account` once more and save. Delete the test case. | On the list, one message says that it was deleted. Nothing says that it was saved. |
| 9 | Open `TC-2`. | The message about the deletion is gone. |

## UAT-S02-30 A person keeps their place when moving between the list and test cases

**Role:** QA engineer (Mia). **Priority:** medium. **Covers:** AC15, screens.
**In place first:** Web Shop has at least 14 test cases, more than fit in the window. `TC-2` is near the end of the list and has ten steps. The window is 1024 x 768. Signed in as Mia. Run this case before case 25.

| # | Step | Expected result |
|---|---|---|
| 1 | Edit `TC-2`, save without changing anything, and go to the list without dismissing the message. | The list opens at the top. |
| 2 | Scroll to the end of the list and open `TC-2`. | It opens at the top. You see the key, the title and "Edit". |
| 3 | Press the browser's Back button. | The list is at the same place as before, with `TC-2` in the window. |
| 4 | Open `TC-2` again, scroll to the version history and open version 1. | Version 1 opens at the top. |
| 5 | Press Back. | `TC-2` is at the version history, where you left it. |

## UAT-S02-31 A choice made while the message is open stays the person's own

**Role:** QA engineer (Mia) and QA lead (Leo). **Priority:** high. **Covers:** AC8.
**In place first:** Mia created the test case `Rate a product` in Web Shop. It is medium, manual and draft, at version 1. Mia and Leo are signed in, each in their own window. Run this case before case 25.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, start editing it. As Leo, change the priority to critical and the kind to automated, and save. | Leo's changes are saved, at version 1. |
| 2 | As Mia, change the title to `Rate a product with stars` and save. | You are told that Leo changed it, and that the priority is now critical and the kind automated. |
| 3 | With the message still open, set the priority back to medium. | The form shows medium, the value from before Leo's change. |
| 4 | Press "Save" instead of a choice in the message. | Nothing of Leo's is overwritten without a word. The message is still there and still lists what Leo changed. |
| 5 | As Leo, change the status to active and save. As Mia, choose "Replace with mine". | You are told again that Leo changed it. The message lists the status, and the form still shows medium. |
| 6 | Choose "Replace with mine" again. | It is at version 2 with your title. The priority is medium, as you chose. The kind is automated and the status active, as Leo chose. |

## UAT-S02-32 A person is not misled when a test case was deleted and its key used again

**Role:** QA engineer (Mia) and QA lead (Leo). **Priority:** medium. **Covers:** AC8, AC9, AC10.
**In place first:** Mia created two test cases in Web Shop, with one step each: key `OLD-1`, title `Print a label`, and key `OLD-2`, title `Print a receipt`. Both are at version 1. Mia has two windows, and Leo has one. Run this case before case 25.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, start editing `OLD-1` in one window and `OLD-2` in the other. In each, add ` in colour` to the title. Do not save yet. | Both forms show your titles. |
| 2 | As Leo, delete `OLD-1`. Create a new test case with the key `OLD-1` and the title `Track a refund`. | The new one is at version 1. |
| 3 | As Mia, save `OLD-1`. | Nothing is saved. The message says that this is another test case with the same key, not that someone changed yours. Your text is still in the form. |
| 4 | Read what you can do now. | It is clear that going on would replace a different test case, and how to look at it first. |
| 5 | Leave the form without saving, and open `OLD-1`. | It is `Track a refund`, unchanged at version 1. |
| 6 | As Leo, delete `OLD-2`. Create a new test case with the key `OLD-2` and the title `Cancel a refund`, and archive it. | The new `OLD-2` is archived. |
| 7 | As Mia, save `OLD-2`. | Nothing is saved, and you are told why. Your text is still in the form. |
| 8 | Restore it from the message, if you are offered that, and save again if needed. | Before anything is replaced, you are told that it is another test case with the same key. |
| 9 | Leave the form without saving, and open `OLD-2`. | It is `Cancel a refund`, unchanged at version 1. |
