---
description: Build an approved slice from database to UI, review and verify it, run UAT, start the app, and stop at Gate 2
argument-hint: <slice id, such as S02>
---

Slice: $ARGUMENTS

## 0. Check first

The slice must be `ready` in `docs/slices.md`, and everything it needs must be `done`. If not, stop and say what is missing. If it is `building`, `review` or `uat`, an earlier run was interrupted: look at what exists and carry on from there.

## 1. Build

Set the status to `building`. Give `slice-builder` the slice id and the spec's path. One builder does the whole slice. If it reports that the spec is wrong or incomplete, take that to the user.

## 2. Review and verify

Set the status to `review`. Run `slice-reviewer` and `slice-verifier` at the same time. Send their findings to the same builder, then have what changed checked again. If something still blocks after three rounds, stop and report it.

## 3. UAT

When nothing blocks and every acceptance criterion passes, set the status to `uat`. Have `uat-tester` write `docs/uat/<id>-test-cases.md`, run the cases and record the run in `docs/uat/runs/`. Send blocking and major problems to the builder, then have the affected cases run again as a new run.

## 4. Hand over

Run every check in `CLAUDE.md` yourself, then start the app as `/run-app` describes. Present:

- what was built, in 3 to 5 points
- check results, the review verdict and the UAT counts
- the paths of the test cases and the latest run
- known problems, anything not tested, and changes from the spec

**GATE 2: STOP.** Do not commit or call the slice done. Ask the user to try it, then run `/approve $ARGUMENTS` or `/revise $ARGUMENTS <what to change>`.
