---
description: Apply the user's feedback to a slice, test it again, and return to Gate 2
argument-hint: <slice id> <feedback>
---

Input: $ARGUMENTS (the first word is the slice id, the rest is the user's feedback)

1. Add the feedback, word for word and dated, under "Feedback" in the slice's spec. S01 has no spec, so create `docs/specs/S01-feedback.md` for it.
2. Sort each item:
   - **Bug, or a criterion not met:** fix it.
   - **New or changed requirement:** update the acceptance criteria and show the user the change. If it is large, stop at Gate 1 again.
   - **Belongs elsewhere:** suggest a slice for it, and do not build it now.
3. Set the status to `building` and send the fixes to `slice-builder`.
4. Set it to `review` and have `slice-reviewer` and `slice-verifier` check what changed.
5. Set it to `uat`. Have `uat-tester` update the test cases if the requirements changed, and record a new run of the affected cases.
6. Run every check in `CLAUDE.md`, and make sure the running app shows the change.

**GATE 2: STOP.** Say what changed for each item and what the user should try again. Then wait for `/approve` or another `/revise`.
