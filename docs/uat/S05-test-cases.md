# UAT test cases: S05 Case reviews

These cases follow whole tasks through the screens, as the people who will use the TMS. They were written on 2026-12-31 from `docs/specs/S05-case-reviews.md` and `docs/slices.md`, before the app was opened. Results are recorded in `docs/uat/runs/`.

Steps say what the person wants to do, not which button to press. If a tester cannot find the way from the screen alone, that is a finding.

A **UAT case** is a test in this document. A **test case** is what the people in it write in the TMS. The **queue** is the list of test cases that wait for a review.

## Before you start

- Use a separate, empty database and your own copy of the app on localhost. `CLAUDE.md` has the commands for a second copy, under "In a worktree". Create the superadmin with the command there, then run `seed` for UAT case 27. It makes the sample projects `web-shop` and `mobile-app`, so the projects below have other short names.
- Create the people, projects and test cases below before UAT case 01, with requests or a script. Reviewing them on the screen is tested in the cases.
- Run the cases in order, unless a case says that it stands alone. If you skip or repeat a case, check its "In place first" line, and note the difference in the run.
- Use a private window or a separate browser for each person who is signed in at the same time.
- Windows are 1280 x 800, unless a case says otherwise. "In sight" means inside the window without scrolling.
- Never write a password or token in these documents. Keep them in a scratch file outside the repo.

Some steps cannot be done on a screen. They are marked:

| Mark | Meaning |
|---|---|
| **[Request]** | Send a request to the API or `/mcp`, the way a script or an AI agent would |
| **[Database]** | Look in the test database with a database client |

All other steps are done on the screen, with a mouse or keyboard.

### People

Choose a different password of at least 12 characters for each person.

| Person | Email | Web Shop, Queue Shop, Long Shop | Mobile App |
|---|---|---|---|
| Ana Ruiz | ana.ruiz@example.com | Admin | none |
| Leo Park | leo.park@example.com | QA lead | none |
| Ida Moss | ida.moss@example.com | QA lead | none |
| Mia Stone | mia.stone@example.com | QA engineer | none |
| Nora Lind | nora.lind@example.com | QA engineer | none |
| Sam Reed | sam.reed@example.com | Viewer | none |
| Otto Berg | otto.berg@example.com | none | Admin |

### Web Shop (`shop`)

Mia wrote everything, unless the table says otherwise. Nothing is waiting for review at the start.

| Key | Title | Content and state |
|---|---|---|
| `PAY-1` | Pay with a saved card | Version 2, never reviewed. Precondition `The customer has a saved card`. Steps `Open the cart`, `Choose the saved card`, `Press Pay`. |
| `ADR-1` | Change the delivery address | Version 1, never reviewed. Steps `Open the profile`, `Change the address`. |
| `CMP-1` | Return an order | Version 2 is approved by Leo. Now at version 4, see below. |
| `EDT-1` | Use a voucher | Version 1, never reviewed. Steps `Open the cart`, `Enter the vuocher code`. |
| `TWO-1` | Log out everywhere | Version 1, never reviewed |
| `COM-1` | Sort the search results | Version 1, never reviewed |
| `ARC-1` | Print an invoice | Version 1, never reviewed |
| `DEL-1` | Made by mistake | Version 1, never reviewed |
| `DEL-2` | Send a gift card | Version 1, never reviewed |
| `WDR-1`, `WDR-2` | Rate a product, Share a product | Version 1, never reviewed |
| `SHR-1`, `SHR-2`, `SHR-3` | See old orders, Order again, Cancel an order | Each starts with the shared step "Sign in as a customer" (`Open the shop`, `Enter the email and password`), then one step of its own. `SHR-1` and `SHR-2` are approved by Leo at version 1. `SHR-3` was never reviewed. |
| `OWN-1` | Export the sales report | Version 1, written by Leo, never reviewed |
| `OWN-2` | Import the price list | Version 1 written by Leo, version 2 by Mia, never reviewed |
| `AGT-1`, `AGT-2` | Follow a parcel, Change a parcel | Version 1, never reviewed |
| `KEY-1`, `PHN-1`, `ERR-1`, `INT-1`, `ROL-1` | Keyboard, Phone, Server, Interrupt and Role check | Version 1, never reviewed, with two steps each |
| `NUM-1`, `NUM-2`, `NUM-3` | Number check 1 to 3 | Version 1, never reviewed |
| `ENT-1`, `ENT-2` | Enter check 1 and 2 | Version 1, never reviewed |
| `KEY-9`, `KEY-10` | First owner, Second owner | Version 1, never reviewed |
| `MEM-1` | Member check | Version 1, never reviewed |
| `BIG-1` | A very long case | Version 1 is approved by Leo. Version 2 replaces about half of the words, evenly spread, in all of its 40 steps of nearly 1,000 characters each. |

`CMP-1` at version 2 has the title `Return an order`, the precondition `An order was delivered`, and the steps `Open the order`, `Choose Return`, `Print the label`. Version 4 has the title `Return a delivered order`, the same precondition, and the steps `Open the order`, `Choose Return and a reason`, `Hand in the parcel`, `Check the refund`.

### The other projects

| Name | Short name | What is in it |
|---|---|---|
| Queue Shop | `queue-shop` | `Q-1` to `Q-5`, "Queue 1" to "Queue 5", submitted by Mia in the order `Q-3`, `Q-1`, `Q-5`, `Q-2`, `Q-4`. `Q-9` "Not submitted" never was. |
| Long Shop | `long-shop` | 60 waiting test cases, "Flow 01" to "Flow 60", submitted in this order |
| Mobile App | `mobile` | `MOB-1` "Unlock the phone", waiting for review |

### Acceptance points

| ID | Point in the spec | Cases |
|---|---|---|
| AC1 | Submit | 01 |
| AC2 | Approve | 02 |
| AC3 | Ask for changes | 03 |
| AC4 | An approval belongs to one version | 04, 12 |
| AC5 | Edited while waiting | 07 |
| AC6 | Compare | 02, 05, 24 |
| AC7 | Queue | 06, 24, 28 |
| AC8 | Comments | 03, 09, 10 |
| AC9 | Withdraw | 11, 29, 30 |
| AC10 | Roles | 15, 25, 31 |
| AC11 | Agents do not approve | 17, 18 |
| AC12 | Own work | 13 |
| AC13 | Isolation and audit | 16, 19 |
| AC14 | MCP | 18 |
| States | Someone who edits is not interrupted, a review does not change the status | 02, 23 |
| Settled | Deleting 14, `case_created_at` 10, 17 and 30, approved by its author 13, withdrawing 11, again without an edit 03, large comparisons 24 | |
| Screens | Empty, loading and error states, small windows, keyboard, in sight, sample data | 01, 02, 05, 08, 10, 20, 21, 22, 27, 29, 31 |
| S01 to S04 | Earlier slices still work | 26 |

**Left out, because a person cannot see them:** whether the audit row is written in the same transaction, the index of the queue, and whether every possible order of simultaneous requests is safe. `slice-verifier` and the automated tests cover these.

---

## UAT-S05-01 A QA engineer sends a test case for review

**Role:** QA engineer (Mia). **Priority:** high. **Covers:** AC1, screens.
**In place first:** the starting data. Signed in as Mia, on Web Shop.

| # | Step | Expected result |
|---|---|---|
| 1 | Find the queue of Web Shop. | The menu leads there. It says "Nothing is waiting for review". |
| 2 | Open `PAY-1`, and find out whether it was reviewed. | It shows "Not reviewed", in sight. |
| 3 | Submit it with the comment `New payment flow`. | The case shows "Waiting for review" for version 2. You see that it worked without scrolling. |
| 4 | Read the review history on the page. | One entry: submitted, version 2, by Mia Stone, with the time and `New payment flow`. |
| 5 | Open the queue. | `PAY-1` is listed with its title, version 2, its priority, Mia Stone, and how long ago. The menu item shows 1. |

## UAT-S05-02 A QA lead reads a new test case and approves it

**Role:** QA lead (Leo). **Priority:** high. **Covers:** AC2, AC6, states, screens.
**In place first:** case 01. Signed in as Leo, on Web Shop.

| # | Step | Expected result |
|---|---|---|
| 1 | Find out from the menu whether something is waiting, and open the review of `PAY-1`. | The menu shows 1. The review shows the whole version 2: title, precondition and three steps. It can be understood that it was never approved before. |
| 2 | Find Mia's comment. | `New payment flow` is on the page, with her name. |
| 3 | Approve it. | You are told, in sight, that version 2 is approved. As nothing else is waiting, you are told that too, or are led to the queue. |
| 4 | Open the queue. | "Nothing is waiting for review". The menu item shows no number, or 0. |
| 5 | Open `PAY-1`. | "Approved, version 2, by Leo Park" with the date. The status of the test case (draft, active) is as before. The history has the approval above the submission. |

## UAT-S05-03 A lead asks for changes, and the author corrects and submits again

**Role:** QA engineer (Mia) and QA lead (Leo), each in their own window. **Priority:** high. **Covers:** AC3, AC8, settled.
**In place first:** `ADR-1` was never reviewed.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, submit `ADR-1` without a comment. | It is waiting. The comment is optional, and the form says so. |
| 2 | As Leo, open its review and ask for changes without a comment. | It is refused. A message at the comment says that one is needed. Nothing is decided. |
| 3 | Enter `Say which address, and what the customer sees` and ask for changes. | You are told that it worked. The case leaves the queue. |
| 4 | As Mia, open `ADR-1`. | "Changes requested", and Leo's comment with his name. She does not have to search for it. |
| 5 | Change the second step to `Change the delivery address`, with the expected result `The new address is shown`, and save. | Version 2. It still says "Changes requested". You can submit it again from here. |
| 6 | Submit it again with the comment `Done`. | "Waiting for review" at version 2. |
| 7 | As Leo, ask for changes again with `Almost there`. As Mia, submit it again without editing it. | It is accepted. The history has all five entries, newest first, each with its version. |

## UAT-S05-04 An approval belongs to the version that was approved

**Role:** QA engineer (Mia). **Priority:** high. **Covers:** AC4.
**In place first:** case 02. Signed in as Mia.

| # | Step | Expected result |
|---|---|---|
| 1 | Edit `PAY-1`: change only the priority, the kind and the status, and add the tag `payment`. Save. | Still version 2, and still "Approved, version 2, by Leo Park". |
| 2 | Edit it again, and change the third step to `Press Pay now`. Save. | Version 3. It shows "Not approved. Version 2 was approved." |
| 3 | Look at version 2 in the history. | It can be seen that version 2 was approved, by whom and when. |
| 4 | Look for what you can do next. | You can submit version 3 for review. |

## UAT-S05-05 A lead sees what changed since the last approved version

**Role:** QA engineer (Mia), QA lead (Leo). **Priority:** high. **Covers:** AC6, screens.
**In place first:** `CMP-1` is approved at version 2 and at version 4 now.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, submit `CMP-1`. As Leo, open its review. | It says that version 2, the last approved one, is compared with version 4. |
| 2 | Read the comparison. | The title has the changed words marked. The precondition is shown as unchanged. `Choose Return` was changed. `Print the label` is gone or changed, and `Hand in the parcel` and `Check the refund` are new or changed. You can tell what the test case looks like now. |
| 3 | Look at the marks without colour. | Words or symbols tell what was added, removed and changed. |
| 4 | From the history of `CMP-1`, compare version 1 with version 3. | You can pick any two versions. The page says which two you see. |
| 5 | Compare a version with itself. | "These versions are the same". |
| 6 | Change the address to version 99. | "Version not found", with a way back. |

## UAT-S05-06 A lead works through the queue

**Role:** QA lead (Leo), QA engineer (Mia). **Priority:** high. **Covers:** AC7.
**In place first:** Queue Shop. Stands alone.

| # | Step | Expected result |
|---|---|---|
| 1 | As Leo, open the queue of Queue Shop. | `Q-3`, `Q-1`, `Q-5`, `Q-2`, `Q-4`, in this order. No `Q-9`, and nothing from other projects. |
| 2 | As Mia, archive `Q-5`. As Leo, reload the queue. | `Q-5` is gone, and the number is 4. |
| 3 | Open the review of `Q-3` and go on to the next one without deciding. | You see `Q-1`. `Q-3` is still waiting. |
| 4 | Approve `Q-1`, and go to the next one. | One step takes you to the next waiting test case, `Q-2`. It is clear which one you see now. |
| 5 | Ask for changes to `Q-2` with `Too short`, and go to the next one. | You see `Q-4`. The comment field is empty. |
| 6 | Approve `Q-4`, then go on until nothing is left. | You come to `Q-3`. After approving it, you are told that nothing else is waiting. |
| 7 | As Mia, restore `Q-5`. As Leo, open the queue. | `Q-5` is back, still waiting. |

## UAT-S05-07 A test case is edited while a lead reviews it

**Role:** QA engineer (Mia) and QA lead (Leo), each in their own window. **Priority:** high. **Covers:** AC5.
**In place first:** `EDT-1` has the typo `vuocher` in step 2.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, submit `EDT-1`. As Leo, open its review and type the comment `Good, thank you`, but do not send it. | The review shows version 1. |
| 2 | As Mia, correct the typo and save. | Version 2, still "Waiting for review". The queue shows version 2. |
| 3 | As Leo, approve. | Nothing is approved. You are told, in sight, that the test case was changed. |
| 4 | Look at what changed. | You are shown what is different between version 1 and version 2. Your comment is still there. |
| 5 | Approve version 2. | "Approved, version 2, by Leo Park". The comment is in the history once. |

## UAT-S05-08 Two leads decide about the same test case

**Role:** QA leads (Leo and Ida), each in their own window. **Priority:** high. **Covers:** states, screens.
**In place first:** `TWO-1` is waiting. Both have its review open.

| # | Step | Expected result |
|---|---|---|
| 1 | As Ida, type `Please check on a phone too`. As Leo, approve. | Leo's approval is saved. |
| 2 | As Ida, ask for changes. | Nothing is decided a second time. You are told that it is no longer waiting, and that Leo Park approved it. Your comment is still there. |
| 3 | Send the comment without deciding. | It is saved as a comment. `TWO-1` stays approved. |
| 4 | Open the address of the review of `TWO-1` again. | It says that it is no longer waiting, who decided, and links to the queue. |

## UAT-S05-09 People talk about a test case without deciding

**Role:** QA lead (Leo), QA engineer (Mia). **Priority:** high. **Covers:** AC8.
**In place first:** `COM-1` was submitted by Mia.

| # | Step | Expected result |
|---|---|---|
| 1 | As Leo, comment `Which order is the default?` in the review, without deciding. | It is listed with his name, version and time. `COM-1` is still waiting. |
| 2 | As Mia, answer `By name` on the page of the test case. | Both comments are there, newest first. |
| 3 | Look for a way to edit or delete a comment, as Mia, Leo and Ana. | There is none. |
| 4 | Send an empty comment, and one of only spaces. | You are told at the field that a comment is needed. |
| 5 | Paste 2,001 characters and send. | You are told that the limit is 2,000. The text was not cut off without a word. Nothing was saved. |
| 6 | Send a comment of two lines with `<b>bold</b>` in it. | It is shown exactly as typed, on two lines. |

## UAT-S05-10 A typed comment does not get lost

**Role:** QA leads (Leo and Ida), QA engineer (Mia), admin (Ana), each in their own window. **Priority:** high. **Covers:** AC8, settled, screens.
**In place first:** Mia submitted `ARC-1`. `DEL-1` was never reviewed.

| # | Step | Expected result |
|---|---|---|
| 1 | As Leo, type `This one is worth keeping` in the review of `ARC-1`. As Mia, archive `ARC-1`. As Leo, ask for changes. | Nothing is saved. You are told that the test case is archived. Your text is still there. |
| 2 | As Mia, restore `ARC-1`. As Leo, ask for changes again. | It works, with your text. |
| 3 | As Leo, type `Why was this written?` in the comment field on the page of `DEL-1`. As Ana, delete `DEL-1`. As Leo, send the comment. | You are told that the test case was not found. Your text is still there, so that you can copy it. |
| 4 | As Mia, make a new test case with the key `DEL-1` and the title `Another case`. As Ida, open it and type a comment. As Ana, delete it. As Mia, make `DEL-1` once more, with the title `A third case`. As Ida, send the comment from the page that is still open. | The comment does not land on the new test case without a word. |
| 5 | As Leo, type a comment in a review and choose another page in the menu. | You are asked first. Staying keeps the text. |
| 6 | Let the session expire, and send the comment. | You are asked to sign in again. After that, your text is back and you can send it. |

## UAT-S05-11 A QA engineer takes a test case back

**Role:** QA engineers (Mia and Nora), QA lead (Leo). **Priority:** high. **Covers:** AC9, settled.
**In place first:** Mia submitted `WDR-1` and `WDR-2`.

| # | Step | Expected result |
|---|---|---|
| 1 | As Leo, open the review of `WDR-1` and type `Fine for me`. As Mia, withdraw `WDR-1`. | It shows "Not reviewed", and can be submitted again. The history has the withdrawal with her name. |
| 2 | As Leo, approve. | Nothing is approved. You are told that it is no longer waiting. You can find out that Mia withdrew it. Your text is still there. |
| 3 | Open the queue. | `WDR-1` is not there. |
| 4 | As Nora, withdraw `WDR-2`, which Mia submitted. | It works. The history shows Nora Lind. |

## UAT-S05-12 A change to a shared step takes approvals back

**Role:** QA engineer (Mia), QA lead (Leo). **Priority:** high. **Covers:** AC4 together with S04.
**In place first:** `SHR-1` and `SHR-2` are approved at version 1. Mia submitted `SHR-3`.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, change only the name of the shared step to `Sign in as a shop customer`. | `SHR-1` is still approved, at version 1. |
| 2 | As Mia, start to change the second step of the shared step to `Enter the email and the password`. Read the page before saving. | It says that 3 test cases get a new version. Note whether you learn that approvals end. |
| 3 | Save, and open `SHR-1` and `SHR-2`. | Both are at version 2, with "Not approved. Version 1 was approved." |
| 4 | Open the queue. | `SHR-3` is still waiting, at version 2. `SHR-1` and `SHR-2` are not in the queue. |
| 5 | As Mia, submit `SHR-1`. As Leo, open its review. | The change of the shared step is shown as a change since version 1. |

## UAT-S05-13 A lead approves their own test case

**Role:** QA lead (Leo). **Priority:** medium. **Covers:** AC12, settled.
**In place first:** `OWN-1` was written by Leo. The last version of `OWN-2` was saved by Mia. Signed in as Leo.

| # | Step | Expected result |
|---|---|---|
| 1 | Submit and approve `OWN-1`. | It works. The test case shows "Approved by its author". |
| 2 | Submit and approve `OWN-2`. | It is approved, without "Approved by its author". |
| 3 | As Sam, open `OWN-1`. | He sees "Approved by its author" too. |

## UAT-S05-14 A test case with a review history cannot be deleted

**Role:** QA engineer (Mia), QA lead (Leo). **Priority:** high. **Covers:** settled.
**In place first:** `DEL-2` was never reviewed.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, submit `DEL-2` and withdraw it. | It shows "Not reviewed", with two entries in the history. |
| 2 | As Leo, delete it. | It is refused or not offered. You can tell that the review history is the reason, and that you can archive it. |
| 3 | Archive it. | It is archived. The history can still be read. There is nothing to comment or submit with, or it is refused with a reason. |

## UAT-S05-15 A viewer and a QA engineer see everything and cannot decide

**Role:** viewer (Sam), QA engineer (Mia). **Priority:** high. **Covers:** AC10.
**In place first:** `COM-1` is waiting.

| # | Step | Expected result |
|---|---|---|
| 1 | As Sam, open the queue and the review of `COM-1`. | He sees the test case and the comments. There is no way to comment or decide, and no empty form. |
| 2 | As Sam, open `COM-1` and `PAY-1`. | He sees the review state and the history. No way to submit or withdraw. |
| 3 | As Mia, open the review of `COM-1`. | She can comment. She cannot approve or ask for changes, and it can be understood that a QA lead decides. |
| 4 | [Request] As Sam, submit, withdraw, comment, ask for changes and approve. As Mia, ask for changes and approve. | `403` each time. |
| 5 | As Ana, look at the members page of Web Shop, at the explanation of the roles. | It says who can review and approve. |

## UAT-S05-16 Nobody outside the project learns anything

**Role:** admin of another project (Otto), QA lead (Leo). **Priority:** high. **Covers:** AC13.
**In place first:** `COM-1` is waiting in Web Shop, `MOB-1` in Mobile App.

| # | Step | Expected result |
|---|---|---|
| 1 | As Otto, open the addresses of the queue, the review of `COM-1` and its comparison in `shop`. | He learns nothing about the project or the test case. |
| 2 | [Request] As Otto, read the queue and the reviews of `COM-1`, submit, withdraw and approve. | `404` "Project not found." each time. |
| 3 | As Leo, open the queue of Web Shop, and the review of `MOB-1` with `shop` in the address. | `MOB-1` is not in the queue. The review says "Test case not found". |

## UAT-S05-17 A pipeline can give feedback but not approve

**Role:** script. **Priority:** high. **Covers:** AC11, API.
**In place first:** a token of Web Shop with the role QA lead. `AGT-1` is waiting at version 1.

| # | Step | Expected result |
|---|---|---|
| 1 | [Request] Approve `AGT-1` with the token. | `403` with "Only a signed-in person can approve a case." |
| 2 | [Request] Comment `Checked by a script`, then ask for changes with `Step 2 is missing`. | Both are saved with `201`. |
| 3 | [Request] Ask for changes with no comment, and again when it is no longer waiting. Ask for changes to version 99 of a waiting test case. | `422` `validation_error`, `409` `conflict` and `409` `stale_version`. |
| 4 | [Request] As Leo, approve a waiting test case with no `case_created_at`. | It is refused with a message about what is missing. |
| 5 | As Mia, open `AGT-1`. | "Changes requested". The history shows the name of the token, and it can be told that this was not a person. |

## UAT-S05-18 An AI agent finds waiting test cases and gives feedback

**Role:** AI agent. **Priority:** high. **Covers:** AC14, AC11.
**In place first:** tokens of Web Shop for an agent with the role QA lead, and with the role viewer. An MCP client. `AGT-2` is waiting.

| # | Step | Expected result |
|---|---|---|
| 1 | [Request] List the tools and read `list_pending_reviews` and `submit_case_review`. | They say what an agent can do, and that only a person approves. |
| 2 | [Request] List the waiting test cases. Compare with the queue on the screen. | The same test cases in the same order. |
| 3 | [Request] Read `AGT-2`, then comment `The expected results are missing`, then ask for changes with `Add expected results`. | Both work. |
| 4 | [Request] Try to approve. | It is refused, with a message the agent can act on. |
| 5 | [Request] Ask for changes to an old version. Comment on a key that does not exist, with no comment, and with an argument the tool does not have. | Each is refused, with a message the agent can act on. |
| 6 | [Request] With the viewer token, list the waiting test cases, then comment. | The list works. The comment is refused. |
| 7 | As Mia, open `AGT-2`. | "Changes requested", with both entries and the name of the agent. |

## UAT-S05-19 An admin can find out who did what

**Role:** admin. **Priority:** medium. **Covers:** AC13.
**In place first:** cases 01 to 03, 11, 17 and 18.

| # | Step | Expected result |
|---|---|---|
| 1 | [Database] Read `audit_logs` for `ADR-1`, `WDR-2`, `AGT-1` and `AGT-2`. | One row for each action in the review history, with the person, the token or the agent that did it. None for refused ones. |

## UAT-S05-20 A review with only the keyboard

**Role:** QA engineer (Mia), QA lead (Leo). **Priority:** high. **Covers:** screens.
**In place first:** `KEY-1` was never reviewed. No mouse.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, open `KEY-1` and submit it with the comment `By keyboard`. | Everything can be reached. You always see what has the focus. After sending, the focus is not lost, and the result is in sight. |
| 2 | As Leo, go from the menu to the queue, and open the review of `KEY-1`. | It can be opened with the keyboard. |
| 3 | Ask for changes with an empty comment. | The focus goes to the comment, with the message. |
| 4 | Enter `Add a step` and ask for changes. | It works. The focus is at the result or at the next step, not at the top of the page without a word. |

## UAT-S05-21 A review on a phone and in a narrow window

**Role:** QA lead (Leo), QA engineer (Mia). **Priority:** high. **Covers:** screens.
**In place first:** `PHN-1` is waiting. `CMP-1` is waiting (case 05). Windows of 375 x 667, 1024 x 768 and 1280 x 800.

| # | Step | Expected result |
|---|---|---|
| 1 | At each width, open the queue, the review of `CMP-1`, a comparison, and the page of `CMP-1`. | Everything can be read and pressed. The page does not move sideways, and nothing is cut off or on top of something else. |
| 2 | At 375 px, as Leo, ask for changes to `PHN-1` with an empty comment, then with `Too small`. | The message and the result are in sight when they appear. |
| 3 | At 375 px, as Mia, open `PHN-1` and submit it again. | The state and Leo's comment are easy to find. The result is in sight. |
| 4 | At 1024 px, as Leo, approve `PHN-1`. | The result is in sight. |

## UAT-S05-22 A person keeps their work when the server is slow or cannot be reached

**Role:** QA lead (Leo). **Priority:** medium. **Covers:** screens.
**In place first:** `ERR-1` is waiting. Something that delays or breaks the requests, such as the network settings of the browser.

| # | Step | Expected result |
|---|---|---|
| 1 | With answers delayed by 3 seconds, open the queue, a review and a comparison. | "Loading the review queue", "Loading the review" and "Comparing versions". |
| 2 | Let the server answer with an error, and open the same three. | Each says that it did not work, and offers "Try again". It never says that nothing is waiting. |
| 3 | Restore the connection and try again. | The content appears. |
| 4 | Break the connection, type `Nearly done` in the review of `ERR-1`, and send it as a comment. | You are told that it did not work. The text is still there. |
| 5 | Restore the connection, and send it with a double click, with answers delayed by 3 seconds. | You can see that it is being sent. The comment is in the history once. |

## UAT-S05-23 A review does not interrupt someone who edits

**Role:** QA engineer (Mia) and QA lead (Leo), each in their own window. **Priority:** medium. **Covers:** states.
**In place first:** `INT-1` is waiting.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, start editing `INT-1` and change its first step. As Leo, approve `INT-1`. | Approved at version 1. |
| 2 | As Mia, save. | It is saved as version 2, without a conflict. |
| 3 | Read the review state. | "Not approved. Version 1 was approved." |

## UAT-S05-24 A long queue and a very long test case

**Role:** QA lead (Leo). **Priority:** medium. **Covers:** AC6, AC7, settled.
**In place first:** Long Shop has 60 waiting test cases. `BIG-1` in Web Shop is at version 2, approved at version 1.

| # | Step | Expected result |
|---|---|---|
| 1 | Open the queue of Long Shop. | It shows the longest waiting ones first, and how many there are in all: 60. |
| 2 | Show the rest. | All 60 are there, each one once. |
| 3 | Open the 50th, and go to the next one. | You see the 51st. |
| 4 | Compare version 1 and 2 of `BIG-1`. | It appears within a few seconds. The texts are shown whole, the old one first, and the page says why there are no marks inside. |

## UAT-S05-25 A lead loses the role during a review

**Role:** QA lead (Leo), admin (Ana). **Priority:** low. **Covers:** AC10.
**In place first:** `ROL-1` is waiting. Leo has its review open and has typed `Looks fine`.

| # | Step | Expected result |
|---|---|---|
| 1 | As Ana, make Leo a QA engineer in Web Shop. As Leo, approve. | Nothing is approved. You are told that your role does not allow it. Your text is still there. |
| 2 | As Ana, make Leo a QA lead again. As Leo, open the review again and approve. | It is approved. |

## UAT-S05-26 Signing in, projects, test cases, tags, search and shared steps still work

**Role:** admin (Ana), QA engineer (Mia), QA lead (Leo). **Priority:** high. **Covers:** S01 to S04.
**In place first:** signed out.

| # | Step | Expected result |
|---|---|---|
| 1 | Sign in as Ana with a wrong password, then with the right one. | First you are told that the email or password is wrong. Then you are signed in. |
| 2 | Create a token `regression-check` in Web Shop, then revoke it. | It is shown once. After revoking, it is no longer active. |
| 3 | As Mia, create a test case `Regression check` with the steps `First` and `Second` and the tag `smoke`. | Saved at version 1, with both steps and the tag. |
| 4 | Move the second step up, and save. | Version 2 with `Second` first. Version 1 has the old order. |
| 5 | Search for `regresion chek`. Filter by the tag `smoke`. Find it with `Ctrl+K`. | It is found each time. |
| 6 | Insert the shared step "Sign in as a shop customer" and save. | Version 3, with the group. |
| 7 | Two people change the title at the same time. | The second one is warned and keeps their text. |
| 8 | Archive it and restore it. | It leaves the list and comes back. |
| 9 | As Leo, delete a test case `Never reviewed` that Mia just made. | You are asked to confirm. It is gone. |

## UAT-S05-27 A developer sees every review state in the sample data

**Role:** sample users. **Priority:** low. **Covers:** screens (sample data).
**In place first:** `seed` was run before the other data was made.

| # | Step | Expected result |
|---|---|---|
| 1 | As the superadmin, open the queue of the sample project. | At least one test case is waiting. |
| 2 | Look for a test case that was never reviewed, one that is waiting, one with changes requested, one approved, and one that was edited after its approval. | Each is there, and its history reads like real work. |

## UAT-S05-28 A lead notices new work from the number in the menu

**Role:** QA lead (Leo), QA engineer (Mia), each in their own window. **Priority:** high. **Covers:** AC7, screens.
**In place first:** `NUM-1` to `NUM-3` were never reviewed. Leo is signed in on Web Shop. Note the number next to "Reviews".

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, submit `NUM-1`. As Leo, open "Tags". | The number is one higher. |
| 2 | As Mia, submit `NUM-2`. As Leo, open the queue. | The list shows both. The number is the same as the number of test cases in the list. |
| 3 | As Leo, change to another browser tab. As Mia, submit `NUM-3`. As Leo, come back to the tab. | The number and the list show the new test case, without a reload. |
| 4 | As Mia, withdraw `NUM-3`. As Leo, open a test case, then the queue. | The number is one lower each time you look at it. |
| 5 | As Mia, submit `NUM-3` again. As Leo, leave the queue open for two minutes without touching it. | Note whether the number or the list changes. It is not meant to. Judge whether that is a problem. |

## UAT-S05-29 A second press of Enter does nothing more

**Role:** QA engineer (Mia), QA lead (Leo). **Priority:** medium. **Covers:** AC1, AC9, screens.
**In place first:** `ENT-1` and `ENT-2` were never reviewed. Only the keyboard.

| # | Step | Expected result |
|---|---|---|
| 1 | As Mia, open the dialog to submit `ENT-1`, go to its button, and press Enter twice quickly. | It is waiting for review. The history has one entry. |
| 2 | Wait a moment, go to "Withdraw", and press Enter once. | It is taken back. One deliberate press is enough. |
| 3 | Submit it again, go to "Withdraw", and press Enter twice quickly. | It is taken back once. No dialog is open, and it is not submitted again. |
| 4 | As Mia, submit `ENT-2`. As Leo, open its review. As Mia, change its first step. As Leo, approve, and read what changed. | He is told that it was changed. |
| 5 | As Leo, go to the button that goes on with version 2, and press Enter twice quickly. | He sees version 2. Nothing is approved, and nothing else happens. |

## UAT-S05-30 Submitting and taking back never reach another test case with the same key

**Role:** QA engineers (Mia and Nora), QA lead (Leo), each in their own window. **Priority:** medium. **Covers:** AC1, AC9, settled.
**In place first:** `KEY-9` and `KEY-10` were never reviewed.

| # | Step | Expected result |
|---|---|---|
| 1 | As Nora, open `KEY-9`, open the dialog to submit it and type `Please look`. As Leo, delete `KEY-9`. As Nora, submit. | Nothing is submitted. She is told that it was deleted. Her text is still there or can be found again. |
| 2 | As Nora, open `KEY-10`, open the dialog and type `Please look`. As Leo, delete `KEY-10`. As Mia, make a new `KEY-10` with the title `New owner`. As Nora, submit. | Nothing is submitted. She is told that it is another test case now. |
| 3 | As Mia, open the new `KEY-10`. | "Not reviewed", without a history. |

A waiting test case has a review history and cannot be deleted. So taking back can only meet a new test case in a request, which `slice-verifier` checks.

## UAT-S05-31 A person who is no longer a member is not told that a test case was deleted

**Role:** QA engineer (Nora), admin (Ana). **Priority:** medium. **Covers:** AC10, AC13, screens.
**In place first:** `MEM-1` exists. Nora has it open and has typed the comment `Still here`.

| # | Step | Expected result |
|---|---|---|
| 1 | As Ana, remove Nora from Web Shop. As Nora, send the comment. | Nothing is saved. It does not say that `MEM-1` was deleted. She can tell that she has no access any more. |
| 2 | Look for the text. | It is still there to copy, or she was told that it is lost. |
| 3 | As Ana, add Nora again as QA engineer. As Nora, open `MEM-1`. | It is there as before, with nothing in its history. |
