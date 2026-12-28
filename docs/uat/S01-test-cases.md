# UAT test cases: S01 Sign in and projects

These cases follow whole tasks through the screens, as the people who will use the TMS. They were written from `docs/slices.md` and the intended behavior given for this slice, before the app was opened. They were updated on 2026-12-28 from `docs/specs/S01-feedback.md`, also before the fixed app was opened. Results are recorded in `docs/uat/runs/`.

Steps say what the person wants to do, not which button to press. If a tester cannot find the way from the screen alone, that is a finding.

## Before you start

- Use a separate, empty database and your own copy of the app on localhost. `CLAUDE.md` has the commands for a second copy, under "In a worktree". Create the superadmin with the command there.
- Run the cases in order. Later cases use the people and projects made in earlier ones. Cases 20 to 24 come after case 19, and case 24 deletes the data.
- Sign out before you sign in as someone else, or use a private window for each person.
- Never write a password or token in these documents. Keep them in a scratch file outside the repo.

### People

Choose a different password of at least 12 characters for each person.

| Person | Email | Rights at the start |
|---|---|---|
| Superadmin | `SUPERADMIN_EMAIL` in `.env` | Superadmin |
| Ana Ruiz | ana.ruiz@example.com | Admin of Web Shop |
| Leo Park | leo.park@example.com | QA lead in Web Shop |
| Quinn Shaw | quinn.shaw@example.com | QA engineer in Web Shop |
| Vera Lind | vera.lind@example.com | Viewer in Web Shop |
| Otto Berg | otto.berg@example.com | Admin of Mobile App, not in Web Shop |

### Acceptance points

| ID | Point in `docs/slices.md` | Cases |
|---|---|---|
| AP1 | Each role can do what it should and gets `403` for the rest | 04, 05, 07, 08, 09, 10, 20, 23 |
| AP2 | A non-member cannot read anything in a project | 09, 11, 12, 14, 20 |
| AP3 | A token is shown once, only its hash is stored, and a revoked token stops working on the API and `/mcp` | 13, 14, 15, 16, 21, 22 |
| AP4 | Only a superadmin can create users | 03, 10, 23 |
| AP5 | Each mutation writes an audit row with the right `actor_ref` | Left out, see below |
| Goal | A user signs in and switches project, and the app shell has a cold-start state | 01, 02, 06, 12, 17, 18, 19 |

### Fixes from `docs/specs/S01-feedback.md`

| ID | Fix | Cases |
|---|---|---|
| P1 | The sign-in page says only what is true about passwords, and the superadmin can show a new user's password | 02, 03 |
| P2 | Each role is explained where one is chosen | 07, 13 |
| P3 | A superadmin in no project is told exactly that | 01, 05 |
| P4 | Leaving a project is confirmed | 05, 20 |
| P5 | People are told that token names cannot be reused, and warned before they lose a new token | 13, 15, 21, 22 |
| P6 | After a session expires during a change, the person is told it was not saved | 18 |
| F1 | Forms explain a blank name or an incomplete email in plain words, under the field | 02, 03, 04, 07, 13, 23 |
| F2 | "Your last change was not saved" stays after a wrong password | 18 |
| F3 | A message about one project goes away when another project is opened | 20 |
| F4 | `clear` asks for the name of the database | 24 |

**Left out, because a person cannot see them on screen:**

- AP5. There is no audit screen in this slice.
- The part of AP3 about storing only the SHA-256 hash.
- The exact `403` for each API route. These cases check what the person sees instead.
- The part of F4 that checks where the open connection really goes.

`slice-verifier` covers these.

---

## UAT-S01-01 The superadmin signs in to an empty system and sees where to start

**Role:** superadmin. **Priority:** high. **Covers:** goal.
**In place first:** an empty database with only the superadmin account.

| # | Step | Expected result |
|---|---|---|
| 1 | Open the app's address. | A sign-in page asks for email and password. |
| 2 | Enter the superadmin email and password and sign in. | You are signed in. The page shows who you are. |
| 3 | Look for what to do next. | The page says you are in no project and offers a way to create one. It does not claim that no projects exist. The way to manage users is visible. |

## UAT-S01-02 A person recovers from sign-in mistakes

**Role:** anyone. **Priority:** high. **Covers:** goal.
**In place first:** signed out.

| # | Step | Expected result |
|---|---|---|
| 1 | Read what the page says about a forgotten password. | It says passwords cannot be reset yet. It does not promise help that does not exist. |
| 2 | Sign in with both fields empty. | You stay on the page. A message under each field says what is missing. |
| 3 | Enter the superadmin email with the password `wrong-password-1` and sign in. | A message says the email or password is wrong. The email is still filled in. |
| 4 | Enter `nobody@example.com` with the password `wrong-password-1` and sign in. | The same message as in step 3, so it does not reveal which emails have accounts. |
| 5 | Enter the superadmin email in capitals, with the right password, and sign in. | You are signed in. |

## UAT-S01-03 The superadmin creates accounts for the team

**Role:** superadmin. **Priority:** high. **Covers:** AP4.
**In place first:** signed in as the superadmin.

| # | Step | Expected result |
|---|---|---|
| 1 | Go to where users are managed. | A list shows only the superadmin, with a way to create a user. |
| 2 | Start creating a user and submit the empty form. | A message under each field says what is needed. No user is created. |
| 3 | Enter the name `Ana Ruiz`, the email `ana.ruiz` and a password, and submit. | A message under the email says in plain words that it is not complete. What you typed is kept. |
| 4 | Correct the email to `ana.ruiz@example.com`, change the password to `short` and submit. | You are told how long the password must be. |
| 5 | Enter a valid password and use the control to show it. | You can read the password you typed, and hide it again. |
| 6 | Submit. | The user is created and appears in the list without a page reload. |
| 7 | Create another user with the same email, `ana.ruiz@example.com`. | You are told that email is already in use. The list still shows one Ana. |
| 8 | Create Leo Park, Quinn Shaw, Vera Lind and Otto Berg from the People table. | All six people are in the list with the right names and emails. |

## UAT-S01-04 The superadmin creates the projects

**Role:** superadmin. **Priority:** high. **Covers:** AP1.
**In place first:** case 03 passed. Signed in as the superadmin.

| # | Step | Expected result |
|---|---|---|
| 1 | Start creating a project and submit the empty form. | A message under each empty field says what is needed. No project is created. |
| 2 | Create a project named `Web Shop`. If a short name is asked for, use `web-shop`. | The project is created and you can open it. |
| 3 | Create another project with the same details. | You are told what is already taken and can correct it. |
| 4 | Change the details to `Mobile App` (`mobile-app`) and submit. | The project is created. Both projects are listed. |

## UAT-S01-05 The superadmin hands a project to its admin

**Role:** superadmin. **Priority:** high. **Covers:** AP1.
**In place first:** cases 03 and 04 passed. Signed in as the superadmin.

| # | Step | Expected result |
|---|---|---|
| 1 | Open Web Shop and go to its members. | The members are listed with their roles. |
| 2 | Add `ana.ruiz@example.com` as admin. | Ana is listed as admin of Web Shop. |
| 3 | Switch to Mobile App and add `otto.berg@example.com` as admin. | Otto is listed as admin of Mobile App. Ana is not in this list. |
| 4 | Leave Mobile App, by removing yourself from the members. | You are asked to confirm and told you will lose access. Afterwards a message confirms that you left Mobile App. "Project not found" is not shown. |
| 5 | Leave Web Shop the same way. | A message confirms that you left Web Shop. "Project not found" is not shown. |
| 6 | Read the projects page. | It says you are in no project. It does not say that no projects exist. |

## UAT-S01-06 A new team member signs in and finds their project

**Role:** project admin (Ana), then a user in no project (Leo). **Priority:** high. **Covers:** goal.
**In place first:** case 05 passed. Leo has an account but is in no project yet.

| # | Step | Expected result |
|---|---|---|
| 1 | Sign in as Leo. | You are signed in. The page says you are in no project yet and what to do about it. |
| 2 | Sign out. | You are back on the sign-in page. |
| 3 | Sign in as Ana. | You are signed in and see Web Shop, and not Mobile App. |
| 4 | Open Web Shop. | The page shows the project's name and leads to members and API tokens. |

## UAT-S01-07 The project admin builds the project team

**Role:** project admin (Ana). **Priority:** high. **Covers:** AP1.
**In place first:** case 05 passed. Signed in as Ana, on the Web Shop members page.

| # | Step | Expected result |
|---|---|---|
| 1 | Add a member with the email field empty. | A message under the field says an email is needed. |
| 2 | Add `leo.prak@example.com`, a mistyped address. | You are told there is no user with that email and what to do. What you typed is kept. |
| 3 | Look at the roles you can choose from. | Each role is explained, and the explanation is true for this version. |
| 4 | Correct the email to `leo.park@example.com`, choose QA lead and add him. | Leo is listed as QA lead. |
| 5 | Add `quinn.shaw@example.com` as QA engineer and `vera.lind@example.com` as viewer. | Both are listed with those roles. |
| 6 | Add `quinn.shaw@example.com` again, as viewer. | You are told Quinn is already a member. Quinn is still a QA engineer. |

## UAT-S01-08 The project admin changes someone's role, and it takes effect

**Role:** project admin (Ana), then the member (Leo). **Priority:** high. **Covers:** AP1.
**In place first:** case 07 passed. Signed in as Ana.

| # | Step | Expected result |
|---|---|---|
| 1 | Change Leo from QA lead to admin. | The list shows Leo as admin, and it is clear the change was saved. |
| 2 | Reload the page. | Leo is still admin. |
| 3 | Sign out, sign in as Leo and open the Web Shop members. | Leo can change and add members. |
| 4 | As Leo, change your own role back to QA lead. | You are warned, or it is clear, that you are giving up admin rights. Afterwards the controls to manage members are gone. |

## UAT-S01-09 The project admin removes a member without locking the project

**Role:** project admin (Ana), then the removed member (Vera). **Priority:** high. **Covers:** AP1, AP2.
**In place first:** case 08 passed. Ana is the only admin of Web Shop. Signed in as Ana. Copy the address of the members page.

| # | Step | Expected result |
|---|---|---|
| 1 | Start removing Vera, then cancel. | You are asked to confirm, by name. After you cancel, Vera is still listed. |
| 2 | Remove Vera and confirm. | Vera is no longer listed. |
| 3 | Try to change your own role to viewer. | You are told the project needs at least one admin. You are still admin. |
| 4 | Try to remove yourself. | You are told the project needs at least one admin. You are still a member. |
| 5 | Sign out, sign in as Vera and look for Web Shop. | Web Shop is not offered. |
| 6 | As Vera, open the address you copied. | The page says "Project not found". No names or emails from Web Shop are shown. |
| 7 | Sign in as Ana and add Vera again as viewer. | Vera is listed as viewer. |

Steps 3 and 4 are not written in `docs/slices.md`. They are here because a superadmin who has not joined a project cannot open it, so a project without an admin could not be repaired from the screens.

## UAT-S01-10 People with fewer rights see what they may do, and no more

**Role:** QA lead (Leo), QA engineer (Quinn), viewer (Vera), project admin (Ana). **Priority:** high. **Covers:** AP1, AP4.
**In place first:** case 09 passed. Web Shop has all four people. Copy the addresses of the members page, the API tokens page and the superadmin's users page.

| # | Step | Expected result |
|---|---|---|
| 1 | Sign in as Quinn and open Web Shop. | The project opens, and you can tell that your role is QA engineer. |
| 2 | Open the members page. | There is no working control to add, change or remove anyone. |
| 3 | Open the address of the API tokens page. | You cannot create or revoke tokens, and the page explains that this needs an admin. |
| 4 | Open the address of the users page. | You are told you do not have access. No users are listed. |
| 5 | Repeat steps 1 to 4 as Vera. | The same, with the role viewer. |
| 6 | Repeat steps 1 to 4 as Leo. | The same, with the role QA lead. |
| 7 | Sign in as Ana. Look for a way to create a user, then open the address of the users page. | There is no way to create a user. The page says you do not have access. |

## UAT-S01-11 Someone outside a project cannot see into it

**Role:** admin of another project (Otto), then the superadmin. **Priority:** high. **Covers:** AP2.
**In place first:** case 10 passed. The superadmin has left both projects. Have the addresses of the Web Shop members and API tokens pages.

| # | Step | Expected result |
|---|---|---|
| 1 | Sign in as Otto and look at the projects offered. | Only Mobile App is offered. |
| 2 | Open the address of the Web Shop members page. | The page says "Project not found". Nothing from Web Shop is shown. |
| 3 | Open the address of the Web Shop API tokens page. | The same as step 2. |
| 4 | From there, get back to your own project. | There is a way back to your projects on the page. |
| 5 | Sign in as the superadmin and open the address of the Web Shop members page. | The page says "Project not found". |

## UAT-S01-12 Someone in two projects switches between them

**Role:** QA engineer in one project and admin in the other (Quinn). **Priority:** high. **Covers:** AP2, goal.
**In place first:** case 11 passed. Sign in as Otto and add `quinn.shaw@example.com` to Mobile App as admin. Then sign out.

| # | Step | Expected result |
|---|---|---|
| 1 | Sign in as Quinn. | Both Web Shop and Mobile App are offered. |
| 2 | Open the Web Shop members page. | It lists Ana, Leo, Quinn and Vera. You cannot manage them. |
| 3 | Switch to Mobile App with the project switcher. | The page shows Mobile App, with only Otto and Quinn as members. You can manage them. |
| 4 | Switch back to Web Shop. | The Web Shop members are shown again, with no controls to manage them. |
| 5 | Reload the page. | You are still in Web Shop. |

## UAT-S01-13 The project admin creates a token for the pipeline

**Role:** project admin (Ana). **Priority:** high. **Covers:** AP3.
**In place first:** case 12 passed. Signed in as Ana in Web Shop.

| # | Step | Expected result |
|---|---|---|
| 1 | Open the API tokens page. | It says there are no tokens yet and offers a way to create one. The roles are explained. Before you create anything, it says that a name cannot be used again. |
| 2 | Create a token with an empty name. | A message under the field says a name is needed. |
| 3 | Create a token named `gitlab-ci`. | The token is shown in full, with a clear warning that it will not be shown again. |
| 4 | Copy the token with the button provided, and save it in your scratch file. | It is clear that the copy worked. What you paste is the full token. |
| 5 | Close the token and reload the page. | `gitlab-ci` is listed. The full token is nowhere on the page, and there is no way to show it again. |
| 6 | Create another token named `gitlab-ci`. | You are told the name is already used. |
| 7 | Create a second token named `nightly` and save it. | Both tokens are listed. |

## UAT-S01-14 The pipeline uses the token, in its own project only

**Role:** a CI pipeline set up by Ana. **Priority:** high. **Covers:** AP2, AP3.
**In place first:** case 13 passed. You need the IDs of both projects. No screen shows them. In a new database they are 1 for Web Shop and 2 for Mobile App, and `GET /api/v1/projects` with the token gives the ID of its own project.

There is no screen for using a token, so steps 1 to 3 send requests the way a pipeline would. Send the token as `Authorization: Bearer <token>`.

| # | Step | Expected result |
|---|---|---|
| 1 | Send `GET /api/v1/projects/<Web Shop id>` with the `gitlab-ci` token. | `200`, with Web Shop's details. |
| 2 | Send the same request with Mobile App's ID. | `404`, with "Project not found". |
| 3 | Send an MCP `initialize` request to `/mcp` with the token. | `200`, with the server's details. |
| 4 | As Ana, reload the API tokens page. | `gitlab-ci` shows that it has been used, or the page makes no claim about use. |

## UAT-S01-15 The project admin revokes a leaked token

**Role:** project admin (Ana), and the pipeline. **Priority:** high. **Covers:** AP3.
**In place first:** case 14 passed. Signed in as Ana, on the Web Shop API tokens page.

Steps 3 and 4 send requests the way a pipeline would.

| # | Step | Expected result |
|---|---|---|
| 1 | Start revoking `gitlab-ci`, then cancel. | You are asked to confirm, by name, and told that whatever uses it will stop working and that its name cannot be used again. After you cancel, it still works. |
| 2 | Revoke `gitlab-ci` and confirm. | The page shows clearly that `gitlab-ci` is revoked. `nightly` is still active. |
| 3 | Send the requests from case 14, steps 1 and 3, with the `gitlab-ci` token. | Both are refused with `401`. |
| 4 | Send the same requests with the `nightly` token. | Both still work. |
| 5 | Create a new token named `gitlab-ci`. | You are told the name cannot be used again, even though that token is revoked. |
| 6 | Create it as `gitlab-ci-2`. | The new token is shown once and listed as active. |

## UAT-S01-16 A token outlives the person who created it, until an admin revokes it

**Role:** project admins (Ana and Leo), and the pipeline. **Priority:** medium. **Covers:** AP3.
**In place first:** case 15 passed. As Ana, make Leo an admin of Web Shop.

Steps 3 and 5 send requests the way a pipeline would.

| # | Step | Expected result |
|---|---|---|
| 1 | Sign in as Leo and create a token named `leo-laptop`. Save it. | The token is shown once and listed. |
| 2 | Sign in as Ana and remove Leo from Web Shop. | Leo is no longer listed. Ana can find out that Leo's token still works. |
| 3 | Send the request from case 14, step 1, with the `leo-laptop` token. | `200`. The token still works. |
| 4 | As Ana, open the API tokens page and revoke `leo-laptop`. | The list shows who created it. It is now shown as revoked. |
| 5 | Repeat step 3. | `401`. |

## UAT-S01-17 A person's session survives a reload and ends when they sign out

**Role:** project admin (Ana). **Priority:** high. **Covers:** goal.
**In place first:** signed in as Ana, on the Web Shop members page.

| # | Step | Expected result |
|---|---|---|
| 1 | Reload the page. | You are still signed in, on the same page. |
| 2 | Sign out. | You are on the sign-in page. |
| 3 | Press the browser's Back button. | No project data is shown. You are asked to sign in. |
| 4 | Open the address of the Web Shop API tokens page. | You are asked to sign in. |
| 5 | Sign in as Ana. | You arrive on the Web Shop API tokens page. |

## UAT-S01-18 A person's session expires while they work

**Role:** project admin (Ana). **Priority:** medium. **Covers:** goal.
**In place first:** start the API with `ACCESS_TOKEN_MINUTES=1`, so a session lasts one minute. Put the old value back afterwards. Quinn is a QA engineer in Web Shop.

| # | Step | Expected result |
|---|---|---|
| 1 | Sign in as Ana and open the Web Shop members page. | The members are listed. |
| 2 | Wait two minutes, then change Quinn's role to viewer. | You are told your session has ended and that your last change was not saved. You are asked to sign in again. |
| 3 | Sign in as Ana with the password `wrong-password-1`. | You are told the email or password is wrong. The message that your last change was not saved is still there. |
| 4 | Sign in as Ana with the right password. | You are back on the Web Shop members page. Quinn's role shown is the one that was saved. |

## UAT-S01-19 A person opens the app while the server is asleep

**Role:** project admin (Ana). **Priority:** medium. **Covers:** goal.
**In place first:** signed out. Stop the API, to stand in for the hosting service putting it to sleep.

| # | Step | Expected result |
|---|---|---|
| 1 | Open the app's address. | The page says the server is starting and that you should wait. It does not show a blank page or a technical error. |
| 2 | Start the API and do nothing else. | The sign-in page appears by itself. |
| 3 | Sign in as Ana and open the Web Shop members page. | The members are listed. |
| 4 | Stop the API and add `otto.berg@example.com` as viewer. | You are told the server cannot be reached. Otto is not shown as added, and what you typed is kept. |
| 5 | Start the API and submit again. | Otto is added once. |

## UAT-S01-20 A person leaves one of their projects

**Role:** QA engineer in one project and admin in the other (Quinn). **Priority:** medium. **Covers:** AP1, AP2, P4, F3.
**In place first:** Quinn is a QA engineer in Web Shop and an admin of Mobile App. Otto is also an admin of Mobile App. Signed in as Quinn, on the Mobile App members page. Copy its address.

| # | Step | Expected result |
|---|---|---|
| 1 | Start removing yourself, then cancel. | You are asked to confirm. After you cancel, you are still a member. |
| 2 | Remove yourself and confirm. | A message confirms that you left Mobile App. "Project not found" is not shown. Mobile App is no longer offered. |
| 3 | Open Web Shop. | The Web Shop members are shown. The message about Mobile App is gone. |
| 4 | Open the address you copied. | The page says "Project not found". |

## UAT-S01-21 The project admin is warned before losing a new token

**Role:** project admin (Ana). **Priority:** high. **Covers:** AP3, P5.
**In place first:** signed in as Ana, on the Web Shop API tokens page.

| # | Step | Expected result |
|---|---|---|
| 1 | Create a token named `release`. | The token is shown. |
| 2 | Go to the members page with the menu. | You are warned that the token will not be shown again, before the page changes. |
| 3 | Choose to stay. | You are still on the API tokens page, and the token is still shown. |
| 4 | Sign out. | You are warned in the same way. |
| 5 | Choose to stay, then say you are done with the token. | The token is no longer shown. |
| 6 | Go to the members page. | The page opens with no warning. |
| 7 | Go back to the API tokens page and create a token named `release-2`. Go to the members page and choose to leave. | The members page opens. |
| 8 | Go back to the API tokens page. | `release-2` is listed. The full token is not shown. |

## UAT-S01-22 The project admin is warned before reloading away a new token

**Role:** project admin (Ana). **Priority:** medium. **Covers:** AP3, P5.
**In place first:** signed in as Ana, on the Web Shop API tokens page.

The browser asks this question itself, so its wording and language depend on the browser.

| # | Step | Expected result |
|---|---|---|
| 1 | Create a token named `reload-test`. | The token is shown. |
| 2 | Reload the page. | The browser asks whether you want to leave or reload the page. |
| 3 | Choose to stay. | The token is still shown. |

## UAT-S01-23 People get clear messages when they fill in forms wrongly

**Role:** superadmin, then project admin (Ana). **Priority:** medium. **Covers:** AP1, AP4, F1.
**In place first:** Ana is an admin of Web Shop.

In every step, the message appears under the field it is about, in plain words and in English. It is not raw server text or a browser pop-up. Nothing is created.

| # | Step | Expected result |
|---|---|---|
| 1 | As the superadmin, create a user with three spaces as the name, the email `test@` and a valid password. | One message says a name is needed. Another says the email is not complete. |
| 2 | Correct the name to `Test Person`. Leave the email as it is and submit. | Only the message about the email is left. What you typed is kept. |
| 3 | Change the email to `test@example` and submit. | A message says the email is not complete. |
| 4 | Cancel. Create a project with three spaces as the name and the short name `test`. | A message says a name is needed. |
| 5 | Enter the name `Test` and the short name `Bad Name!`, and submit. | A message says which characters the short name can have. |
| 6 | Sign in as Ana. Add the member `vera.lind@`. | A message says the email is not complete. |
| 7 | Create a token named `My Token`. | A message says which characters the name can have. |

## UAT-S01-24 A developer empties their local database without deleting the wrong one

**Role:** developer. **Priority:** medium. **Covers:** F4.
**In place first:** a separate test database with data in it. Check the database name in your copy's `.env` before you start. This case runs in a terminal, because clearing has no screen.

| # | Step | Expected result |
|---|---|---|
| 1 | Run the `clear` command from `CLAUDE.md`. | It names the database and asks you to type that name. |
| 2 | Type `wrong-name`. | It says nothing was deleted. The app still shows the same users. |
| 3 | Run it again and type the right name. | It says the data was deleted. |
| 4 | Sign in as the superadmin and open the users page. | Only the superadmin is listed. |
