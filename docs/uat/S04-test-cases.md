# UAT test cases: S04 Shared steps

These cases follow whole tasks through the screens, as the people who will use the TMS. They were written on 2026-12-31 from `docs/specs/S04-shared-steps.md` and `docs/slices.md`, before the app was opened. Results are recorded in `docs/uat/runs/`.

Steps say what the person wants to do, not which button to press. If a tester cannot find the way from the screen alone, that is a finding.

A **UAT case** is a test in this document. A **test case** is what the people in it write in the TMS. A **shared step** has a name and holds one or more steps.

## Before you start

- Use a separate, empty database and your own copy of the app on localhost. `CLAUDE.md` has the commands for a second copy, under "In a worktree". Create the superadmin with the command there.
- Create the people, projects, test cases and shared steps below before UAT case 01, with requests or a script. Making and using them on the screen is tested in the cases.
- Run the cases in order, unless a case says that it stands alone. If you skip or repeat a case, check its "In place first" line, and note the difference in the run.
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

| Person | Email | Web Shop | New Shop | Big Shop | Mobile App |
|---|---|---|---|---|---|
| Ana Ruiz | ana.ruiz@example.com | Admin | Admin | Admin | none |
| Leo Park | leo.park@example.com | QA lead | none | QA lead | none |
| Mia Stone | mia.stone@example.com | QA engineer | QA engineer | QA engineer | none |
| Sam Reed | sam.reed@example.com | Viewer | Viewer | none | none |
| Otto Berg | otto.berg@example.com | none | none | none | Admin |

### Web Shop (`web-shop`)

| Shared step | Steps (actions) | State |
|---|---|---|
| Choose a delivery address | Open the address book. Choose the first address. | used in `LONG-01` to `LONG-12` |
| Empty the cart | Remove every item. | used only in version 1 of `OLD-1` |
| Old sign-in page | Open the old page. Enter the customer number. | used in `OLD-2`, then archived |
| Made by mistake | Do nothing. | never used |
| Open the order history | Open the account menu. Choose Orders. | used in `ORD-1` and `ORD-2` |
| Print the receipt | Open the receipt. Press Print. | used in `ORD-3` |

| Key | Title | Steps |
|---|---|---|
| `TC-2` | Change the email address | Open the profile. Change the email address. It is at version 3, after two changes of the title. |
| `LONG-01` to `LONG-12` | Long delivery 01 to 12 | 98 steps `Check point 1` to `Check point 98`, then the shared step "Choose a delivery address". 100 in all. |
| `OLD-1` | Buy again | Version 1 has the shared step "Empty the cart". Version 2 has the one step `Start with an empty cart`. |
| `OLD-2` | Sign in on the old page | The shared step "Old sign-in page", then `Press Continue`. |
| `ORD-1` | Cancel an order | The shared step "Open the order history", then `Cancel the newest order`. |
| `ORD-2` | Return an order | The shared step "Open the order history", then `Choose Return`. Archived. |
| `ORD-3` | Print an old receipt | `Open an old order`, then the shared step "Print the receipt". |

### The other projects

| Name | Short name | What is in it |
|---|---|---|
| New Shop | `new-shop` | nothing |
| Empty Shop | `empty-shop` | nothing. Only Mia is a member, as QA engineer. |
| Mobile App | `mobile-app` | The shared step "Unlock the phone" with the step `Enter the code` |
| Big Shop | `big-shop` | The shared step "Open the shop" with 3 steps, used in 500 test cases `TC-1` to `TC-500`, "Flow 001" to "Flow 500". 60 more shared steps, "Routine 01" to "Routine 60", with one step each. |

### Acceptance points

| ID | Point in the spec | Cases |
|---|---|---|
| AC1 | Create | 01, 05 |
| AC2 | Insert | 02, 03 |
| AC3 | Edit once | 03 |
| AC4 | Old versions | 03, 10 |
| AC5 | Rename | 04 |
| AC6 | All or nothing | 06 |
| AC7 | Where used | 07 |
| AC8 | Delete | 08, 19 |
| AC9 | Archive | 09, 15, 20 |
| AC10 | Turn into normal steps | 10 |
| AC11 | Another project | 11 |
| AC12 | Two people at once | 12, 13, 14 |
| AC13 | Many cases | 16 |
| AC14 | Roles and audit | 17, 18, 19 |
| AC15 | MCP | 20 |
| Screens | Empty, loading and error states, unsaved work, long library, small windows, keyboard, sample data | 01, 05, 21, 22, 23, 24, 25, 26, 29 |
| S03 | Search finds the text of shared steps | 27 |
| S01 to S03 | Earlier slices still work | 28 |

**Left out, because a person cannot see them:**

- The number of database statements in AC13. Case 16 measures the time.
- Whether the audit rows of AC14 are written in the same transaction.
- That no lock order can ever deadlock (AC12). Case 14 only tries many saves at the same moment.

`slice-verifier` and the automated tests cover these.

---

## UAT-S04-01 A QA engineer learns what shared steps are and makes the first one

**Role:** viewer (Sam), then QA engineer (Mia). **Priority:** high. **Covers:** AC1, screens.
**In place first:** the starting data. Sam is signed in on New Shop. Mia is signed in on New Shop, in another window.

| # | Step | Expected result |
|---|---|---|
| 1 | As Sam, find the shared steps of New Shop. | The menu leads there. The empty page explains what a shared step is, with an example. There is nothing to create one with. |
| 2 | As Mia, open the same page. | The same explanation, and a way to make a new one. |
| 3 | Switch to Web Shop and open its shared steps. | "Choose a delivery address", "Empty the cart", "Made by mistake", "Open the order history" and "Print the receipt" are listed by name, each with its number of steps, the number of test cases that use it, and the last change. "Old sign-in page" is not there. |
| 4 | Make a new shared step named `Sign in as a customer` with the steps `Open the shop` (expected: `The home page is shown`), `Select Sign in` and `Enter the email and password` (data: `customer@example.com`). | It is saved, and you see its three steps. It says that no test case uses it yet. |
| 5 | Go back to the library. | It is in the list, with 3 steps and "Used in 0 cases" or the same in other words. |

## UAT-S04-02 A QA engineer inserts a shared step with only the keyboard

**Role:** QA engineer (Mia). **Priority:** high. **Covers:** AC2.
**In place first:** case 01. Signed in as Mia, on the Web Shop list. Put the mouse away from here on.

| # | Step | Expected result |
|---|---|---|
| 1 | Start a new test case. Enter the key `TC-1`, the title `Pay with a saved card`, and two steps: `Open the site` and `Pay for the order`. | The form has steps 1 and 2. You always see what has the focus. |
| 2 | Insert the shared step "Sign in as a customer" between steps 1 and 2. Find it by typing `customer`. | You can choose the place and the shared step without the mouse. The dialog shows enough to pick the right one. |
| 3 | Look at the form and at what has the focus. | The dialog is gone, and the focus is at the new group or right next to it. The form shows 5 steps numbered 1 to 5. Steps 2 to 4 are grouped under "Sign in as a customer". |
| 4 | Go through the group with Tab. | Its step text cannot be changed here. It is clear why, and where it can be changed. |
| 5 | Move the group down and up again, and save. | Moving works with the keyboard, and the numbers follow. `TC-1` is saved at version 1, with 5 steps and steps 2 to 4 under the name of the shared step, which is a link. |

## UAT-S04-03 A changed step is corrected once and shows in every test case

**Role:** QA engineer (Mia), then viewer (Sam). **Priority:** high. **Covers:** AC2, AC3, AC4.
**In place first:** case 02. `TC-2` is at version 3. Signed in as Mia.

| # | Step | Expected result |
|---|---|---|
| 1 | Edit `TC-2` and insert "Sign in as a customer" before its first step, with the mouse. Save. | `TC-2` is at version 4, with 5 steps. |
| 2 | Open the shared step. | It says that 2 test cases use it, and links to `TC-1` and `TC-2`. |
| 3 | Start editing it. | Before you change anything, it is clear that a change to the steps changes test cases, and how many. |
| 4 | Change its second step to `Select Sign in at the top right`. Read the page again, but do not save yet. | It says that this changes 2 test cases. You understand that saving is enough to change them, and that they get a new version. |
| 5 | Save. | You are told that it worked and that 2 test cases were updated. |
| 6 | Open `TC-1`, then `TC-2`. | `TC-1` is at version 2 and `TC-2` at version 5. Both show the new text as part of the group. |
| 7 | Look at the version history of `TC-1`. | Version 2 was made by Mia Stone. |
| 8 | Open version 1 of `TC-1`, as Sam. | It shows `Select Sign in`, the old text. |

## UAT-S04-04 A shared step gets a better name without touching the test cases

**Role:** QA engineer (Mia). **Priority:** high. **Covers:** AC5.
**In place first:** case 03. Signed in as Mia.

| # | Step | Expected result |
|---|---|---|
| 1 | Edit "Sign in as a customer" and change only the name to `Sign in as a shop customer`. Read the page, but do not save yet. | It does not claim that test cases get a new version. |
| 2 | Save. | It is saved. You are not told that test cases were updated. |
| 3 | Open `TC-1`. | Still at version 2. The group has the new name. |
| 4 | Open version 1 of `TC-1`. | The group has the new name, with the old step text. |
| 5 | Start editing the shared step again, change nothing and save. | Nothing is changed. `TC-1` stays at version 2. |

## UAT-S04-05 A person corrects mistakes in a new shared step

**Role:** QA engineer (Mia). **Priority:** medium. **Covers:** AC1, rules.
**In place first:** signed in as Mia, on a new shared step in Web Shop.

| # | Step | Expected result |
|---|---|---|
| 1 | Save the empty form. | You are told that the name and the action of the step are needed, at the fields. |
| 2 | Enter the name `print the receipt` and the action `Go`. Save. | Either it is refused because "Print the receipt" exists, or it is saved as a different name. If it is saved, note it as confusing. |
| 3 | Enter the name `Print the receipt` and save. | You are told at the name that it is taken. Your text is still there. |
| 4 | Enter the name `Old sign-in page` and save. | You are told that it is taken. You can understand it, although the library does not show that name. |
| 5 | Paste a name of 201 characters and save. | You are told that the limit is 200 characters. The name was not cut off without a word. |
| 6 | Enter the name `Fifty steps`. Add steps until there are 50, and try to add one more. | You can add 50. You cannot add another one, and you can tell why. |
| 7 | Leave without saving. | You are asked first. Nothing was made. |

## UAT-S04-06 An edit that does not fit into every test case changes nothing

**Role:** QA engineer (Mia). **Priority:** high. **Covers:** AC6.
**In place first:** `LONG-01` to `LONG-12` have 100 steps each. Signed in as Mia.

| # | Step | Expected result |
|---|---|---|
| 1 | Edit "Choose a delivery address": change step 2 to `Choose the second address` and add a third step, `Confirm the address`. Save. | Nothing is saved. You are told that some test cases would have more than 100 steps. Ten of them are named, and you can tell that there are more. |
| 2 | Look at the form. | Your text is still there. The message is where you can see it. |
| 3 | Open `LONG-03` in another window. | Still at version 1, with the old text in steps 99 and 100. |
| 4 | Remove the third step and save. | It is saved, and 12 test cases were updated. |
| 5 | Edit `LONG-05`, and try to insert "Print the receipt". Save if the form lets you. | You are told that a test case can have 100 steps at most. Nothing is lost. |

## UAT-S04-07 A QA engineer sees where a shared step is used, archived test cases too

**Role:** QA engineer (Mia). **Priority:** high. **Covers:** AC7.
**In place first:** "Open the order history" is used in `ORD-1` and `ORD-2`. `ORD-2` is archived. Signed in as Mia.

| # | Step | Expected result |
|---|---|---|
| 1 | Open "Open the order history". | `ORD-1` and `ORD-2` are listed with key and title. `ORD-2` is marked as archived. |
| 2 | Change its second step to `Choose My orders`. Before you save, read how many test cases change. | It says 2, and it can be understood that archived ones are included. |
| 3 | Save, and open `ORD-2` from the list of test cases. | It is archived, at version 2, with the new text. |
| 4 | Restore `ORD-2`. | It is active again, with the new text. |
| 5 | Edit `ORD-1`, remove the shared step from it and save. Open the shared step again. | Only `ORD-2` is listed. |

## UAT-S04-08 A QA lead deletes a shared step nobody ever used, and keeps the others

**Role:** QA engineer (Mia), then QA lead (Leo). **Priority:** high. **Covers:** AC8.
**In place first:** the starting data. Mia and Leo are signed in, each in their own window.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, open "Made by mistake". | You can edit and archive it. You cannot delete it. |
| 2 | As Leo, open "Print the receipt". | It cannot be deleted, or trying to is refused with a message that suggests archiving. You can tell why. |
| 3 | As Leo, open "Empty the cart". | It says that no test case uses it now. It still cannot be deleted, and you can tell that an earlier version of a test case used it. |
| 4 | As Leo, open "Made by mistake" and delete it. | You are asked to confirm. Then you are in the library, it is gone, and you are told so. |
| 5 | As Mia, reload the page of "Made by mistake". | "Shared step not found", with a way to the library. |

## UAT-S04-09 An outdated shared step is archived and brought back

**Role:** QA engineer (Mia). **Priority:** high. **Covers:** AC9.
**In place first:** "Print the receipt" is used in `ORD-3`. Signed in as Mia.

| # | Step | Expected result |
|---|---|---|
| 1 | Archive "Print the receipt". | It says that it is archived. You understand what this means for the test cases that use it. You cannot edit it any more. |
| 2 | Go to the library. | It is not among the current ones, but among the archived ones, next to "Old sign-in page". |
| 3 | Edit `ORD-3`: change the title to `Print a very old receipt`, add a step `Check the paper` at the end, and save. | It is saved, with the shared step still in it. |
| 4 | Edit `ORD-3` again and try to insert "Print the receipt" a second time. | It is not offered. |
| 5 | Leave the editor and restore the shared step. | It is current again, can be edited, and is offered in the editor. |

## UAT-S04-10 One test case needs its own wording, so the shared step becomes normal steps

**Role:** QA engineer (Mia). **Priority:** high. **Covers:** AC10, AC4.
**In place first:** case 04. `TC-2` uses "Sign in as a shop customer". Signed in as Mia.

| # | Step | Expected result |
|---|---|---|
| 1 | Edit `TC-2`. Look at the group and find how to change its text only in this test case. | From the words on the screen you can tell what "Turn into normal steps" does, and that the shared step itself stays as it is. |
| 2 | Turn the group into normal steps. | The steps are still at the same place, with the same text and numbers, and can be edited. The focus is not lost. |
| 3 | Change `Enter the email and password` to `Enter the email and the wrong password`, and save. | `TC-2` is at its next version, with your text and without a group. |
| 4 | Open the shared step. | Its text is unchanged. Only `TC-1` is listed. |
| 5 | Open the version of `TC-2` before this change. | It still shows the group with its name. |

## UAT-S04-11 Nobody reaches the shared steps of another project

**Role:** QA engineer (Mia), script. **Priority:** high. **Covers:** AC11.
**In place first:** "Unlock the phone" exists in Mobile App. A token of Web Shop with the role QA engineer.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, open the address of "Unlock the phone", but with `web-shop` in it instead of `mobile-app`. | "Shared step not found", with a link to the library. Its name is not shown. |
| 2 | Open the address in `mobile-app` itself. | You learn nothing about the project or the shared step. |
| 3 | [Request] As Mia, change the steps of `TC-1` to the id of "Unlock the phone". | `404` with "Shared step not found." |
| 4 | [Request] Do the same with an id that does not exist. | The same answer, word for word. |
| 5 | Look at `TC-1`. | Still at the same version, with the same steps. |

## UAT-S04-12 Two people edit the same shared step, and nobody's work is lost

**Role:** QA engineer (Mia) and QA lead (Leo). **Priority:** high. **Covers:** AC12.
**In place first:** "Sign in as a shop customer" is used in `TC-1`. Both are signed in, each in their own window.

| # | Step | Expected result |
|---|---|---|
| 1 | Both start editing the shared step. Leo changes its first step to `Open the shop in a new window` and saves. | Leo's change is saved. |
| 2 | Mia changes the third step to `Enter the email address and password` and saves. | Nothing is saved. Mia is told that Leo Park changed it, and sees what is different. Her text is still there. |
| 3 | Mia chooses to look at Leo's version or to keep hers, whatever the screen offers. Go for a result with both changes. | It is clear what each choice does. No one's text is replaced without a word. |
| 4 | Save. | The shared step has both changes. `TC-1` shows both. |

## UAT-S04-13 A shared step changes while someone edits a test case that uses it

**Role:** QA engineer (Mia) and QA lead (Leo). **Priority:** high. **Covers:** AC12.
**In place first:** `ORD-3` uses "Print the receipt". Both are signed in.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, start editing `ORD-3` and add a step `Compare the total` at the end. Do not save yet. | The form shows your step. |
| 2 | As Leo, change step 2 of "Print the receipt" to `Press Print and choose a printer`, and save. | 1 test case was updated. |
| 3 | As Mia, save. | Nothing is saved. Mia is told that the test case was changed, and by whom. She can understand that it was the shared step. Her step is still there. |
| 4 | Continue in the way the message offers, so that your step is kept. | The test case has your step and Leo's new text. The old text did not come back. |

## UAT-S04-14 Many people save test cases and a shared step at the same moment

**Role:** script. **Priority:** medium. **Covers:** AC12.
**In place first:** ten test cases `RACE-1` to `RACE-10` in New Shop that use a shared step "Race".

| # | Step | Expected result |
|---|---|---|
| 1 | [Request] Twenty times: change the text of "Race", and at the same moment save a new title for all ten test cases. | Every answer is a success or `409` `stale_revision`. No other error. Nothing takes longer than a few seconds. |
| 2 | Open the shared step and three of the test cases. | All show the text of the last successful change. |

## UAT-S04-15 A shared step is archived while someone is about to insert or edit it

**Role:** QA engineer (Mia) and QA lead (Leo). **Priority:** medium. **Covers:** AC9.
**In place first:** "Empty the cart" is current. Both are signed in.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, start a new test case `Race with the archive`, and insert "Empty the cart". Do not save. | The group is in the form. |
| 2 | As Leo, archive "Empty the cart". As Mia, save. | Nothing is saved. Mia is told that "Empty the cart" is archived, and can tell what to do. Her text is still there. |
| 3 | As Mia, turn the group into normal steps and save. | It is saved. |
| 4 | As Leo, restore it. As Mia, start editing it and change its step. As Leo, archive it again. As Mia, save. | Nothing is saved. Mia is told that it is archived. Her text is still there. |

## UAT-S04-16 A shared step used in 500 test cases is corrected

**Role:** QA engineer (Mia). **Priority:** high. **Covers:** AC13.
**In place first:** "Open the shop" in Big Shop. Signed in as Mia.

| # | Step | Expected result |
|---|---|---|
| 1 | Open "Open the shop". | It says 500 test cases. The list shows the first ones, and a way to see more. |
| 2 | Change its first step to `Open the shop in the browser`. Read the page. | It says that 500 test cases change. |
| 3 | Save, and measure the time until you see the result. | Less than 5 seconds. You are told that 500 were updated. |
| 4 | Open `TC-1`, `TC-250` and `TC-500`. | All at version 2, with the new text. |

## UAT-S04-17 A viewer reads everything and changes nothing

**Role:** viewer (Sam). **Priority:** high. **Covers:** AC14.
**In place first:** signed in as Sam, on Web Shop.

| # | Step | Expected result |
|---|---|---|
| 1 | Open the library, the archived ones, and "Sign in as a shop customer". | You see the names, the steps and where it is used. Nothing to create, edit, archive or delete. |
| 2 | Open `TC-1`. | The group and the link to the shared step are there. |
| 3 | Open the address for a new shared step, and the one for editing one. | You are told that your role does not allow it, and can go back. No form. |
| 4 | [Request] As Sam, create, edit, archive, restore and delete a shared step. | `403` each time. |

## UAT-S04-18 An admin can find out who changed which shared step

**Role:** admin. **Priority:** medium. **Covers:** AC14.
**In place first:** cases 01 to 04, 08 and 09.

| # | Step | Expected result |
|---|---|---|
| 1 | [Database] Read `audit_logs` for "Sign in as a customer" and for `TC-1` and `TC-2`. | One row for creating it and one for each change, with the person. For the change in case 03, also one row each for `TC-1` and `TC-2`. For the rename, none for the test cases. |
| 2 | [Database] Read them for archiving, restoring and deleting. | One row for each, with the person. |

## UAT-S04-19 A pipeline can write shared steps but not delete them

**Role:** script. **Priority:** medium. **Covers:** AC8, AC14, API.
**In place first:** a token of Web Shop with the role QA lead, which is the highest a token can have, and one with the role QA engineer.

| # | Step | Expected result |
|---|---|---|
| 1 | [Request] With the QA engineer token, create the shared step `Made by a script`, change its step, archive it twice and restore it twice. | All succeed. The second archive and restore change nothing. |
| 2 | [Request] Delete it with each token. | `403` both times, with a message that explains it. |
| 3 | [Request] Create a shared step without steps, with 51 steps, with an empty name, and with a step that is itself a shared step. | `422` each time, with the field that is wrong. |
| 4 | [Request] Send the id of "Print the receipt" in a test case together with other step text. | The text of the shared step is stored. The other text is ignored. |
| 5 | As Mia, open the library. | It is clear that "Made by a script" was last changed by a token. |

## UAT-S04-20 An AI agent reads and writes test cases with shared steps

**Role:** AI agent. **Priority:** high. **Covers:** AC15, AC9.
**In place first:** a token of Web Shop with the role QA engineer, an MCP client.

| # | Step | Expected result |
|---|---|---|
| 1 | [Request] List the tools and read the descriptions of `create_test_case` and `update_test_case`. | They explain `shared_step_id`, and warn that leaving the id out of `steps` removes the link. There is no tool to delete. |
| 2 | [Request] Get `TC-1`. | All 5 steps in full, in order. The group has the id and name of the shared step. |
| 3 | [Request] Create the test case `Agent signs in` with the id of the shared step, then a step `Look around`. | It is created. The answer or a read shows the steps in full. |
| 4 | [Request] Change the last step to `Look around slowly`, sending the id again. | Version 2, still linked. |
| 5 | [Request] Try the id of an archived shared step, of one in Mobile App, and one that does not exist. | Each is refused with a message the agent can act on. The last two get the same message. |
| 6 | As Mia, open `Agent signs in`. | It shows the group. The history shows that the agent wrote it. |

## UAT-S04-21 A person is asked before losing unsaved work, and gets it back

**Role:** QA engineer (Mia). **Priority:** high. **Covers:** screens.
**In place first:** signed in as Mia on Web Shop.

| # | Step | Expected result |
|---|---|---|
| 1 | Edit "Print the receipt", change a step and choose another page in the menu. | You are asked first. Staying keeps your text. |
| 2 | Press the browser's Back button. | You are asked again. |
| 3 | Let the session expire, and save. | You are asked to sign in again. After that, your text is back and you can save it. |
| 4 | In Empty Shop, start a new test case with the title `Half done` and try to insert a shared step. | The dialog says that there are none yet, and offers to make one in a new tab. |
| 5 | Follow it, and make the shared step `First shared step` with one step in the new tab. Go back to the first tab. | `Half done` is still in the form. You can insert the new shared step without a reload. |

## UAT-S04-22 A QA engineer finds one shared step among many

**Role:** QA engineer (Mia). **Priority:** medium. **Covers:** screens, API.
**In place first:** 61 shared steps in Big Shop. Signed in as Mia.

| # | Step | Expected result |
|---|---|---|
| 1 | Open the library of Big Shop. | It shows the first 50 by name, and how many there are. |
| 2 | Show the rest. | All 61 are shown. |
| 3 | Search for `routine 5`. | The ones with this in their name are shown, whatever the capitals. |
| 4 | Search for `nothing like this`. | You are told that nothing was found, and can clear the search. It is not the page for an empty library. |
| 5 | In a test case, insert "Routine 60". | You can find it in the dialog, by typing or by going on through the list. |

## UAT-S04-23 A person writes and corrects a shared step with only the keyboard

**Role:** QA engineer (Mia). **Priority:** medium. **Covers:** screens.
**In place first:** signed in as Mia, on the library of Web Shop. No mouse.

| # | Step | Expected result |
|---|---|---|
| 1 | Make the shared step `Keyboard only` with the steps `One`, `Two` and `Three`. Move `Three` to the top, and remove `Two`. | Everything can be reached. The focus is always visible and never jumps to the top of the page. |
| 2 | Save. | It is saved with `Three` and `One`. |
| 3 | Edit it, change a step and save. | The result can be read, and the focus is on the page, not lost. |
| 4 | Open the insert dialog in a new test case, and close it with Escape. | The focus is back on the button that opened it. |

## UAT-S04-24 A person uses shared steps on a phone and in a narrow window

**Role:** QA engineer (Mia). **Priority:** medium. **Covers:** screens.
**In place first:** a window 375 px wide, then one of 1024 x 768. Signed in as Mia.

| # | Step | Expected result |
|---|---|---|
| 1 | At 375 px, open the library, a shared step, its editor, and `TC-1`. | Everything can be read and pressed. The page does not move sideways. |
| 2 | At 375 px, insert a shared step into a new test case and save it. | The dialog fits the window. It works. |
| 3 | At 375 px, edit a shared step that is used, and save. | The notice about the test cases can be seen before saving, and the result after it. |
| 4 | At 1024 px, open the same pages. | Nothing is cut off or on top of something else. |

## UAT-S04-25 A person keeps their work when the server is slow or cannot be reached

**Role:** QA engineer (Mia). **Priority:** medium. **Covers:** screens.
**In place first:** signed in as Mia on Web Shop. Something that delays or breaks the requests, such as the network settings of the browser.

| # | Step | Expected result |
|---|---|---|
| 1 | With answers delayed by 3 seconds, open the library, a shared step and the insert dialog. | Each says that it is loading. |
| 2 | Break the connection, and open the same three. | Each says what is wrong and offers to try again. In the dialog, this is inside the dialog. |
| 3 | Restore the connection and try again. | The content appears. |
| 4 | With answers delayed by 3 seconds, make a new shared step `Slow server` and press save twice quickly. | You can see that it is being saved. It is made once. |
| 5 | Break the connection, change its step and save. | You are told that it did not work. Your text is still there. |
| 6 | Restore the connection and save again. | It is saved. |

## UAT-S04-26 A person loses the right to edit while the editor is open

**Role:** QA engineer (Mia), then admin (Ana). **Priority:** low. **Covers:** AC14.
**In place first:** Mia is editing "Print the receipt" and has changed a step. Ana is on the members page.

| # | Step | Expected result |
|---|---|---|
| 1 | As Ana, make Mia a viewer. As Mia, save. | You are told that it was not saved and that your role does not allow it. |
| 2 | As Ana, make Mia a QA engineer again. As Mia, reload the shared step. | Mia can edit it again. Its text is the one before. |

## UAT-S04-27 Search finds a test case by the text of its shared steps

**Role:** QA engineer (Mia). **Priority:** medium. **Covers:** S03 together with S04.
**In place first:** "Open the order history" is used in `ORD-2`, which is active. Signed in as Mia.

| # | Step | Expected result |
|---|---|---|
| 1 | Change the second step of "Open the order history" to `Choose Purchases` and save. | It is saved. |
| 2 | Search for `purchases` in the list of test cases. | `ORD-2` is found. |
| 3 | Change the second step to `Zebra crossing` and save. Search for `purchases` again, then for `zebra crossing`. | `purchases` finds nothing. `zebra crossing` finds `ORD-2`. |

## UAT-S04-28 Signing in, projects, test cases, tags and search still work as before

**Role:** project admin (Ana), QA engineer (Mia), QA lead (Leo). **Priority:** high. **Covers:** S01, S02, S03.
**In place first:** signed out.

| # | Step | Expected result |
|---|---|---|
| 1 | Sign in as Ana with a wrong password, then with the right one. | First you are told that the email or password is wrong. Then you are signed in. |
| 2 | On the members page of New Shop, add Leo as a viewer, then change his role to QA lead. | Both are saved. |
| 3 | Create a token named `regression-check` in Web Shop, then revoke it. | The token is shown once. After revoking, it is no longer active. |
| 4 | As Mia, create a test case `Regression check` in Web Shop with the steps `First` and `Second` and the tag `smoke`. | Saved at version 1, with both steps and the tag. |
| 5 | Move the second step up, and save. Then change only the priority to high, and save. | Version 2 with `Second` first, and still version 2 after the priority. Version 1 has the old order. |
| 6 | Search for `regresion chek` in the list. Filter by the tag `smoke`. Find it with `Ctrl+K`. | It is found each time. |
| 7 | Select two test cases in the list and add the tag `batch`. | Both have it. |
| 8 | Two people change the title of `Regression check` at the same time. | The second one is warned and keeps their text. |
| 9 | Archive it and restore it. | It leaves the list and comes back. |
| 10 | As Leo, delete a test case `Made by mistake` that Mia just made. | You are asked to confirm. It is gone. |

## UAT-S04-29 A developer tries shared steps with the sample data

**Role:** developer, then a sample user. **Priority:** low. **Covers:** screens (sample data).
**In place first:** all other cases are done, because this one deletes their data. Check the name of your database before you start.

| # | Step | Expected result |
|---|---|---|
| 1 | [Terminal] Run the `clear` command from `CLAUDE.md`, type the name of the database, then run `seed`. | Both work, and say what they did. |
| 2 | Sign in as the sample QA engineer and open the shared steps. | There are 2, used in 4 test cases together, and one archived. They read like real work. |
| 3 | Open one of the test cases. | It shows the group. |
| 4 | [Terminal] Run `seed` again. | Nothing is added twice. |
