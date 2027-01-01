# Pending fixes

Status: draft, 2026-12-31. The user asked to file the minor points here. Nothing in it is built. The user decided when to do it (see "Answers"), and has not approved the suggested fixes yet.

Small problems that acceptance tests found in finished features and that were left for later. None of them loses saved data or gives a wrong result. Together they are one round of fixes, not a slice: no new feature, no new tables and no new endpoints.

## How to use this list

- Every fix has an acceptance criterion with the same number: `F1` is done when `AC1` is true.
- The steps to repeat a problem are in the run named under "Found in".
- New minor problems get the next free number. Numbers are never used twice.
- When a fix is accepted, set its status to `done` with the date. Do not delete the row.

## Overview

| ID | Slice | Problem | Found in | Status |
|---|---|---|---|---|
| F1 | S04 | The notice about how many test cases will change is out of sight when the editor opens | S04 run 01, P1 | open |
| F2 | S04 | At the limit, the reason why no step can be added is far from the grey buttons | S04 run 01, P2, and run 02 | open |
| F3 | S04 | "Turn into normal steps" does not say what it leaves alone | S04 run 01, P3 | open |
| F4 | S04 | The number of affected test cases can be out of date while editing | S04 run 01, P4 | open |
| F5 | S03 | Changed rows move out of sight after a bulk change at 1024 px | S03 run 02, P7 | open |
| F6 | S03 | Nothing in view says that a change of tags was refused after losing the role | S03 run 02, P8 | open |
| F7 | S03 | On a phone, the result of renaming or deleting a tag is out of sight | S03 run 02, P9 | open |
| F8 | S02 | "Remove" on a step with text has no question and no undo | S02 run 01, P4 | open |
| F9 | S02 | "Load more" waits about 80 seconds before it says that something is wrong | S02 run 01, P5 | open, try it again first |
| F10 | S04 | Only the headline of a conflict message is in view | S04 run 02, P5 | open |
| F11 | S04 | Enter in "Name" changes test cases before the notice was in view | S04 run 02, P6 | open |
| F12 | S04 | After losing the role, "Save" seems to do nothing | S04 run 02, P7 | open |
| F13 | S05 | A review opened again within about 10 seconds can show its old state | S05 run 02, P9 | open |
| F14 | S05 | A typed comment is lost when its writer is removed from the project | S05 run 02, P10 | open |
| F15 | S05 | After a refused submission, a quick second Enter skips the message | S05 run 02, P11 | open |
| F16 | S05 | On a phone, part of the version history is outside the window | S05 run 02, P6 | open |
| F17 | S02 | Enter twice on "Archive" archives the test case and restores it | S05 run 02 | open |
| F18 | S04 | A speed test can fail when the disk is slow | Checks of S05 | open |
| F19 | S06 | The message after losing the QA lead role uses an internal name and offers a useless "Try again" | S06 run 01, P4 | open |
| F20 | S06 | A file without keys that repeats the title on each row gives one test case for each step, without a hint | S06 run 01, P5 | open |
| F21 | S06 | On a phone with a Spanish browser, the page to choose a file is too wide | S06 run 03, P8 | done, 2027-01-01 |
| F22 | S06 | After an expired session, a refused import "may have worked" | S06 run 03, P9 | open |
| F23 | S06 | Two Qase suites with the same path get the same tag, without a word | Code review of S06 | open |
| F24 | S06 | After 50 unknown values, the import offers no more of them | Code review of S06 | open |
| F25 | S06 | Some lists with numbers become one step, without a hint | Code review of S06 | open |
| F26 | S06 | An export can be too big to import again, and nothing says so | Code review of S06 | open |
| F27 | S05 | A test with two approvers at once sometimes fails | Checks of S06 | done, 2027-01-01 |
| F28 | S06 | The choice of commas or semicolons is forgotten | S06 run 04, P11 | open |
| F29 | S06 | A row added by hand to an export can lose a `'`, without a word | S06 run 04, P12 | open |

## Import and export (S06)

The code review found F23 to F26 by running or reading the code. No acceptance test has them yet.

### F19 Say in plain words that the role is missing

- **Problem:** Leo has a preview open while an admin makes him a viewer. When he imports, he reads "This needs the qa_lead role in the project." next to "Try again", which cannot help.
- **Suggested fix:** use the name of the role that the screens use, and leave out "Try again". The same for every page, because S04 has the same words.
- **AC19:** in the situation above, Leo reads that only a QA lead or an admin can import, and there is no "Try again".

### F20 Notice test cases with the same title

- **Problem:** a file without keys has the title on every step row. Each row becomes a test case with one step. This follows the rules of the spec, but a team could import hundreds of them without noticing.
- **Suggested fix:** a hint in the preview, such as "40 new cases have the same title as the one above. Add a key to join their steps."
- **AC20:** a file with two rows, the same title and no key shows the hint with the right number. A file with different titles shows none.

### F21 Fit the page to choose a file on a phone

- **Problem:** at 375 px with a browser in Spanish, the file field makes the page 398 px wide, so it moves sideways.
- **Suggested fix:** let the field shrink with the page.
- **AC21:** at 375 px no step of the import moves sideways, with a browser in English and in Spanish.

### F22 Do not doubt an import that was refused

- **Problem:** the session expires while a preview is open. Leo presses "Import", signs in again and presses "Preview". He reads "The last import got no answer and may have worked", although the server refused it.
- **Suggested fix:** show this message only when no answer came. A refusal is an answer.
- **AC22:** in the situation above there is no such message. After a lost connection it is still there.

### F23 Name suites that share a tag

- **Problem:** a suite named `ui/cart` at the top and a suite `cart` inside `ui` have the same path, so both become `suite: ui/cart`. The same happens with two suites of the same name in the same place. Answer 8 in the spec of S06 says that two different suites never get the same tag. The Qase export of the user has no such suites.
- **Suggested fix:** say it in the preview, in the table of suites with a changed tag.
- **AC23:** in both situations the preview names the suites that share a tag, or gives them different tags, as the user decides.

### F24 Offer all unknown values

- **Problem:** the import lists at most 50 unknown values, and values that already have a meaning count too. With 60 different priorities, the last 10 can never be given a meaning, and their test cases stay errors.
- **Suggested fix:** list the values without a meaning first.
- **AC24:** a file with 60 unknown priorities can be imported completely after giving each a meaning.

### F25 Notice numbered steps that were not split

- **Problem:** a cell such as `1.Open` and `2.Pay` on two lines, or with a space or a word such as "Steps:" in front of the numbers, becomes one step. Only the number of steps in the preview shows it.
- **Suggested fix:** split when only spaces are different, and otherwise show a hint at the test case.
- **AC25:** numbered lines with spaces in front are split. Any other cell with two or more numbered lines that stays one step has a hint in the preview.

### F26 Say when an export cannot be imported again

- **Problem:** an export has no limit, but an import takes at most 5 MB, 5,000 test cases and 50,000 steps. The dialog says that both files can be imported again. This does not matter with the planned 300 to 2,000 test cases.
- **Suggested fix:** say it in the dialog when the file is over a limit, and suggest exporting parts of the list with filters.
- **AC26:** an export over a limit says so after the download. A smaller one does not.

### F28 Remember what separates the columns

- **Problem:** whoever needs the other separator than the browser language suggests, such as somebody in Colombia with a browser in English, has to choose it again for each export.
- **Suggested fix:** remember the choice in the browser, for the export and the sample file.
- **AC28:** after choosing and downloading, the same choice is there when the dialog is opened again, and after a reload.

### F29 Say when a protecting sign is removed from text written by hand

- **Problem:** the import takes the protecting `'` out of a TMS export. A row that somebody added to that file by hand can have such a sign as part of its text: `'+' is a sign` becomes `+' is a sign`. This follows the rules of the spec, and the sample file is not affected.
- **Suggested fix:** explain the signs next to the export and in the preview of an export.
- **AC29:** in the export dialog, and in the preview of a file that was exported here, one sentence says what the added `'` is and that the import removes it.

## Case reviews (S05)

### F13 Show the current state of a review

- **Problem:** Leo has a review open while Mia archives the test case. She restores it, and the queue lists it again. When Leo opens the review a few seconds later, it still says that the case is archived. Opening it once more helps.
- **Suggested fix:** always ask again when a review is opened, as the queue does.
- **AC13:** in the situation above, and after withdrawing and submitting again, the review shows the current state as soon as it has loaded. Nobody can decide before that.

### F14 Keep a comment when its writer leaves the project

- **Problem:** Nora types a comment, and an admin removes her from the project. When she sends it, she reads that she is no longer a member, but her text is gone.
- **Suggested fix:** keep the text on the screen to copy, as after losing a role.
- **AC14:** Nora reads why her comment was not sent and can copy it. The same is true on the review page and in the submit dialog. Nothing of the project is shown any more.

### F15 Do not skip the message of a refused submission

- **Problem:** the test case changes while the submit dialog is open. "Submit for review" becomes "Go on with version 3", so a quick second Enter presses that and the message is gone. If the key belongs to another test case by then, the comment is lost too. Nothing is submitted.
- **Suggested fix:** move the focus to the message when a submission is refused.
- **AC15:** after pressing Enter twice, up to 0.8 seconds apart, the message is still there, and so is the comment. A screen reader announces the message.

### F16 Fit the version history on a phone

- **Problem:** at 375 px the version history on the page of a test case is 704 px wide. "Approved" and "Compare with version" are out of sight until the table is swiped.
- **Suggested fix:** show each row as a block with its column names, as the review queue does.
- **AC16:** at 375 px every value and link of the version history can be read and used without scrolling sideways. It is still a table for a screen reader.

### F27 A test of approving at the same moment that does not depend on luck

- **Problem:** `test_everyone_edits_and_reviews_at_once` expects that each of two approvers approves something. They compete for a few submissions, so now and then one gets none. It failed once in the checks of S06, and a copy of its workload did the same on `main`. No approval was wrong.
- **Suggested fix:** count what both approvers did together.
- **AC27:** the test still fails when an approval lands on a version that nobody read. It passes 50 times in a row, also while other tests run.

## Shared steps (S04)

### F1 Say at the top how many test cases will change

- **Problem:** the editor of a shared step says "Used in 2 cases. Changing the steps gives each of them a new version." only below the last step, next to "Save". With 3 steps at 1280 x 800 it is more than half a window below the edge.
- **Suggested fix:** show the same notice above the steps as well, below the name. Keep the one next to "Save".
- **AC1:** Mia opens the editor of a shared step that is used in 2 test cases. Without scrolling she reads that 2 test cases will change, at 1280 x 800, 1024 x 768 and 375 px. A shared step that no test case uses shows no such notice.

### F2 Explain at the button why no more steps can be added

- **Problem:** at 50 steps in a shared step, and at 100 in a test case, "Add step", "Insert below" and "Insert shared step" are grey. The reason is written above step 1, which run 01 missed. Whoever adds step 50 is about 15,700 px below it.
- **Suggested fix:** repeat the reason next to "Add step" as soon as the limit is reached, and let a screen reader announce it once.
- **AC2:** next to "Add step", at 50 steps the shared step editor says that a shared step can have at most 50 steps. At 100 steps the test case editor says that a test case can have at most 100, with the steps of shared steps counted. The line goes away when a step is removed.

### F3 Say what "Turn into normal steps" does

- **Problem:** the group in the test case editor says only "A shared step. Its text cannot be changed here." Nothing says that the button affects only this test case. The sentence after pressing it is only for screen readers.
- **Suggested fix:** explain it next to the button, and show the sentence afterwards to everyone. No question before it, because nothing is saved until "Save".
- **AC3:** before pressing the button, Mia can read that only this test case changes and that the shared step stays as it is. Afterwards she sees that the steps are now normal steps that no longer follow the shared step.

### F4 Never change more test cases than the editor said

- **Problem:** Mia edits a shared step that no test case uses. Leo inserts it in a test case. Mia saves without any notice, and his test case gets a new version. With other numbers, the editor shows the old one.
- **Suggested fix:** the editor sends the number it showed. If more test cases use the shared step by now, the server refuses with `409`, and the editor keeps the text, shows the new number and lets her save again. Requests without a number, such as those of pipelines, work as before.
- **AC4:** in the situation above, nothing is saved at the first "Save". Mia keeps her text, reads that 1 test case will change, and saves it with a second "Save". Two people saving at the same moment cannot get around this check.

### F10 Show the whole conflict message

- **Problem:** two people edit the same shared step, and the second one saves. The headline "Leo Park changed this shared step..." is at the lower edge of the window. The explanation, "Open the latest version", "Replace with mine" and "Save" need scrolling. The test case editor does the same.
- **Suggested fix:** after a conflict, scroll so that the message starts at the top of the window, and give it the focus.
- **AC10:** at 1280 x 800, with the steps of P5 in S04 run 02, Mia sees the headline, the explanation and the first button without scrolling, in both editors. Her text is still there.

### F11 Do not change test cases with Enter in "Name"

- **Problem:** Mia changes a step of a shared step that 2 test cases use, clicks into "Name" and presses Enter. Both test cases get a new version, although the notice was never in view. There is no undo.
- **Suggested fix:** F1 puts the notice in view. In addition, Enter in "Name" does not save when saving would change test cases. "Save" does.
- **AC11:** in the situation above, Enter saves nothing, and "Save" works. Enter still saves a new shared step, and one that no test case uses.

### F12 Say in view that a save was refused

- **Problem:** an admin makes Mia a viewer while she edits a shared step. She presses "Save". One message is above the window and the other just below it, "Save" is gone, and neither says that nothing was saved. The server does refuse the change.
- **Suggested fix:** the same as for F6: say it where the person is.
- **AC12:** Mia reads in view that her role changed and that nothing was saved. Her text stays readable, so she can copy it. The same is true in the test case editor.

### F18 A speed test that does not depend on the disk

- **Problem:** the test that edits a shared step used in 500 test cases allows 5 seconds. Alone the edit takes about 0.8 seconds. In full runs it took 11 to 15 seconds a few times. In the one that was looked into, the disk of the database had stalled for 8 and 11 seconds. S05 and `main` are equally fast.
- **Suggested fix:** keep the check on the number of statements, and judge the time by the best of a few tries.
- **AC18:** the test still fails when the edit needs a statement for each test case. It passes in ten full runs in a row.

## Tags and search (S03)

### F5 Keep the changed rows in view after a bulk change

- **Problem:** at 1024 px, a new tag can make the tags column wider. The date in "Last change" then wraps, every row grows from 52 to 71 px, and the rows that were just changed move out of sight.
- **Suggested fix:** fixed column widths, so that a tag never changes the width of another column. The rows in view should also stay where they are when rows above them grow.
- **AC5:** at 1024 x 768, with the steps of P7 in S03 run 02, the changed rows are still in view after applying, and the date takes as many lines as before.

### F6 Say in view that nothing was changed

- **Problem:** an admin makes Mia a viewer while her "Change tags" box is open. When she applies, the box and the bar disappear. The only message is at the top of the page, out of sight, and does not say that the tags stayed as they were.
- **Suggested fix:** keep the bar until it is dismissed, and show the refusal there like other errors of a bulk change.
- **AC6:** Mia reads in view, without scrolling, that her role changed and that no tags were changed. A screen reader announces it once. The search field still works afterwards.

### F7 Show the result of a tag change where the person is

- **Problem:** at 375 px, after renaming or deleting one of the last tags on a long page, the message is at the top, out of sight or only partly in view.
- **Suggested fix:** show the message at the bottom of the window, as the bulk change of tags does.
- **AC7:** at 375 px, with ten or more tags, the message after renaming or deleting the last one is in view, and the list does not move. It covers neither the changed row nor the control that has the focus.

## Test cases (S02)

### F8 Bring a removed step back

- **Problem:** "Remove" on a step with text removes it at once. The only way back is to leave the form and lose every other change. A tester lost a step this way by accident, with the keyboard.
- **Suggested fix:** an "Undo" after removing, instead of a question before it, so that removing many steps stays quick. The same for a shared step in a test case, and in the editor of shared steps.
- **AC8:** after removing step 3 of 5, Mia presses "Undo" and has it back in the same place with the same text. "Undo" can be reached with the keyboard, and stays until the next change to the steps or until saving. Removing an empty step offers none.

### F9 Say sooner that the server does not answer

- **Problem:** with the server down, "Load more" shows only "Loading more" for about 80 seconds. A reload of the page explains at once that the server may be waking up.
- **Try it again first:** this was seen once, in S02. Lists and search changed in S03 and S04, and later runs saw a hint about a sleeping server on other screens, with "Try again" after about 90 seconds.
- **Suggested fix:** say after a few seconds that waking the server can take a minute, wherever a list loads more. Keep the long wait itself, because a sleeping server on the free plan needs it.
- **AC9:** with the server down, every "Load more" says within 10 seconds that the server may be waking up. When it gives up, it offers "Try again", and the rows that were already loaded stay.

### F17 Archive with one press, and not restore with the next

- **Problem:** pressing Enter twice on "Archive" archives the test case and restores it at once, because "Restore" takes the place of the button. No message says so. "Restore" has the same problem.
- **Suggested fix:** move the focus to the text that says what happened, as after submitting for review.
- **AC17:** after pressing Enter twice on "Archive", up to 0.8 seconds apart, the test case is archived. The same is true for "Restore". A screen reader announces the result.

## For every fix

- It has a test that fails without it, or a measurement in a real browser where a test cannot see it.
- It works with the keyboard and at 375 px, and an automated accessibility check finds nothing new.
- The affected acceptance tests run again as a new run.

## Out of scope

- The points under "Worked, but could confuse" in the runs. They are remarks, not failures. One that turns out to bother people gets a number here.
- What is listed under "Before the first public deployment" in `docs/slices.md`.

## Open questions

1. **F4: refuse the first save, or only tell it afterwards?** Suggested: refuse, because the spec of S04 promises that the number is shown before saving. It is the only fix that also changes the server.
2. **F8: "Undo" after removing, or a question before it?** Suggested: "Undo".
3. **F23: may two Qase suites with the same path share a tag?** Suggested: yes, if the preview says so, because they read the same in Qase too.

## Answers

- **When should these be fixed?** The user, on 2026-12-31: "After S04 is accepted". All together in one round, on a branch of its own. The points of S04 do not hold up accepting it. F10 to F12 were added after this answer. Later that day the user put the round off with "Not now". F13 to F18 were added when S05 was accepted. F19 to F29 were added on 2027-01-01, before S06 was accepted.
