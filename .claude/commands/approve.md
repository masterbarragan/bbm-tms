---
description: Record the user's acceptance of a slice and commit it (Gate 3)
argument-hint: <slice id>
disable-model-invocation: true
---

Slice: $ARGUMENTS

Typing this command is the user's acceptance of the slice. Never run it for them.

1. The slice must be `uat` in `docs/slices.md`, with a run in `docs/uat/runs/`. If not, stop and explain. If the latest run has blocking problems, list them and ask whether to go on.
2. Update `README.md` for this slice, in plain words and only with what the user can do now:
   - Add the feature to "What works today" and take it out of "Planned".
   - Correct anything the slice changed: the early development note, setup steps, addresses, sample data, checks, the technology table and folders.
   - Run any command you add or change, and check that every link to a file in the project works.
3. Run every check in `CLAUDE.md`. If anything fails, do not commit: report it and leave the status alone.
4. Show `git status`, what changed in the README, the files you will commit (always with `README.md`) and the message:

   ```
   feat(<id>): <title>

   <2 to 4 points>

   Test cases: docs/uat/<id>-test-cases.md
   ```

   Add any attribution lines the session asks for. Check that no `.env` file, password or token is included.

**GATE 3: STOP.** Ask for a final yes.

When the user says yes, set the slice to `done` in `docs/slices.md` with today's date below its heading (`Accepted: YYYY-MM-DD`). Stage the listed files by name and commit them. Do not push. Then name the slices that can start next and suggest `/spec` for the first.
