# S01 feedback

S01 was built before specs existed, so its acceptance points are in `docs/slices.md`.

## Round 1, 2026-12-28

The user asked to fix all six problems from `docs/uat/runs/S01-run-01.md`.

| ID | Decision |
|---|---|
| P1 | Say on the sign-in page only what is true today: passwords cannot be reset yet. Let the superadmin show the password while creating a user. The reset itself stays in "Before the first public deployment". |
| P2 | Explain each role where one is chosen, for members and for tokens. Say only what is true in the current version. |
| P3 | Tell a superadmin who is in no project exactly that, without saying that no projects exist. |
| P4 | Confirm that the user left the project, and do not show "Project not found". |
| P5 | Say that a token name cannot be used again before the token is created and when it is revoked. Warn before leaving the page while a new token is shown. |
| P6 | When a session expires during a change, say after the return to sign-in that the change was not saved. |

Found while checking these fixes, and also fixed:

- Forms explain a blank name or an incomplete email in plain words, not with raw server text.
- "Your last change was not saved" stays on the sign-in page after a wrong password.
- A message about one project goes away when another project is opened.
- `clear` asks for the name of the database, and also checks where the open connection really goes.

## Checked by hand, 2026-12-28

The user tried the two steps that UAT run 02 could not, in their own browser. Both work: the Copy button (UAT-S01-13, step 4) and the question before a reload (UAT-S01-22, step 2).
