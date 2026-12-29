import { act, screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { ANA, ROOT, apiError, expectAccessible, fakeApi, openApp } from "../test/app";

const WEB = { id: 1, name: "Web shop", slug: "web", role: "admin" };
const APP = { id: 2, name: "Mobile app", slug: "app", role: "admin" };
const ana = { user_id: 1, email: "ana@example.com", name: "Ana", role: "admin" };
const bob = { user_id: 2, email: "bob@example.com", name: "Bob", role: "viewer" };
const EXPIRED = apiError(401, "Your session has expired.");
const API = {
  "GET /api/v1/projects": { body: [WEB, APP] },
  "GET /api/v1/projects/1/members": { body: [ana, bob] },
  "GET /api/v1/projects/1/tokens": { body: [] },
  "GET /api/v1/projects/2/tokens": { body: [] },
};

test("sign-in promises no password reset", async () => {
  fakeApi({});
  openApp("/login");
  expect(await screen.findByText(/A forgotten password cannot be reset yet/)).toBeVisible();
  expect(screen.queryByText(/Forgot your password/)).not.toBeInTheDocument();
});

test("the password of a new user can be shown and hidden with the keyboard", async () => {
  fakeApi({ ...API, "GET /api/v1/users": { body: [ROOT] } });
  const { user, container } = openApp("/users", ROOT);
  await user.click(await screen.findByRole("button", { name: "New user" }));
  const password = screen.getByLabelText("Password");
  expect(password).toHaveAttribute("type", "password");
  await user.type(password, "a long password");
  await user.tab();
  expect(screen.getByRole("button", { name: "Show password" })).toHaveFocus();
  await user.keyboard("{Enter}");
  expect(password).toHaveAttribute("type", "text");
  expect(password).toHaveValue("a long password");
  expect(screen.getByText("The password is shown.")).toHaveAttribute("role", "status");
  await expectAccessible(container);
  expect(screen.getByRole("button", { name: "Hide password" })).toHaveFocus();
  await user.keyboard(" ");
  expect(password).toHaveAttribute("type", "password");
  expect(screen.getByText("The password is hidden.")).toBeInTheDocument();

  await user.keyboard(" ");
  expect(password).toHaveAttribute("type", "text");
  await user.click(screen.getByRole("button", { name: "Create user" }));
  expect(password).toHaveAttribute("type", "password");
});

test("each role is explained where a member gets one", async () => {
  fakeApi({ ...API, "POST /api/v1/projects/1/members": { status: 201, body: bob } });
  const { user, container } = openApp("/p/web/members", ANA);
  const role = await screen.findByLabelText("Role");
  expect(role).toHaveAccessibleDescription(/create, edit, archive and restore test cases/);
  await user.selectOptions(role, "Admin");
  expect(role).toHaveAccessibleDescription(/add and remove members, change roles/);
  await user.click(screen.getByText("What each role can do"));
  const guide = within(screen.getByRole("group"));
  for (const name of ["Viewer", "QA engineer", "QA lead", "Admin"])
    expect(guide.getByText(name)).toBeVisible();
  await expectAccessible(container);
  // Adding someone resets the list, and the explanation with it.
  await user.type(screen.getByLabelText("Email"), "bob@example.com{Enter}");
  await screen.findByText("Bob was added.");
  expect(role).toHaveValue("qa_engineer");
  await waitFor(() => expect(role).toHaveAccessibleDescription(/create, edit, archive and restore test cases/));

  const change = screen.getByLabelText("Role of Bob");
  await user.selectOptions(change, "Admin");
  expect(change).toHaveAccessibleDescription(/add and remove members/);
  expect(screen.getByRole("button", { name: "Save role of Bob" })).toHaveAccessibleDescription(
    /add and remove members/,
  );
});

test("a token form explains its roles, and that a name is used up", async () => {
  fakeApi({
    ...API,
    "GET /api/v1/projects/1/tokens": { body: [TOKEN] },
  });
  const { user } = openApp("/p/web/tokens", ANA);
  expect(await screen.findByLabelText("Role")).toHaveAccessibleDescription(/create, edit, archive and restore test cases/);
  await user.click(screen.getByText("What each role can do"));
  const guide = within(screen.getByRole("group"));
  expect(guide.getByText("QA lead")).toBeVisible();
  expect(guide.queryByText("Admin")).not.toBeInTheDocument();
  expect(screen.getByLabelText("Name")).toHaveAccessibleDescription(/only once in a project/);
  await user.click(screen.getByRole("button", { name: "Revoke ci" }));
  expect(screen.getByRole("dialog")).toHaveTextContent("The name ci cannot be used again");
});

test("someone in no project is told so, not that there are none", async () => {
  fakeApi({ "GET /api/v1/projects": { body: [] } });
  const first = openApp("/projects", ROOT);
  expect(await screen.findByText("You are not in any project")).toBeVisible();
  expect(screen.getByText(/Superadmins see only the projects they belong to/)).toBeVisible();
  expect(screen.queryByText(/No projects yet|first project/)).not.toBeInTheDocument();
  first.unmount();
  openApp("/projects", ANA);
  expect(await screen.findByText("Ask a project admin to add you.")).toBeVisible();
});

const TOKEN = {
  id: 7,
  name: "ci",
  kind: "ci",
  role: "viewer",
  created_by: "Ana",
  created_at: "2026-12-28T10:00:00Z",
  revoked_at: null,
};

async function openNewToken() {
  const api = fakeApi({
    ...API,
    "POST /api/v1/projects/1/tokens": { status: 201, body: { ...TOKEN, token: "tms_secret" } },
  });
  const app = openApp("/p/web/tokens", ANA);
  await app.user.type(await screen.findByLabelText("Name"), "ci{Enter}");
  await screen.findByLabelText("Token");
  return { ...api, ...app };
}
const reloadIsAllowed = () => window.dispatchEvent(new Event("beforeunload", { cancelable: true }));

test("a shown token is not lost by going elsewhere without a question", async () => {
  const { user, router, container } = await openNewToken();
  const ask = () => screen.findByRole("dialog", { name: "Leave without the token?" });
  const stay = async () => {
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Token")).toHaveValue("tms_secret");
    expect(router.state.location.pathname).toBe("/p/web/tokens");
  };

  await user.click(screen.getByRole("link", { name: "Members" }));
  await ask();
  await expectAccessible(container);
  await stay();
  await user.selectOptions(screen.getByLabelText("Project"), "Mobile app");
  await ask();
  await stay();
  expect(screen.getByLabelText("Project")).toHaveValue("web");
  await user.click(screen.getByRole("button", { name: "Sign out" }));
  await ask();
  await stay();
  expect(reloadIsAllowed()).toBe(false);

  await user.click(screen.getByRole("link", { name: "Members" }));
  await ask();
  await user.click(screen.getByRole("button", { name: "Leave" }));
  expect(await screen.findByRole("cell", { name: "Bob" })).toBeVisible();
  expect(reloadIsAllowed()).toBe(true);
});

test("signing out with a shown token works after the question", async () => {
  const { user } = await openNewToken();
  await user.click(screen.getByRole("button", { name: "Sign out" }));
  await user.click(await screen.findByRole("button", { name: "Leave" }));
  expect(await screen.findByLabelText("Password")).toBeVisible();
});

test("after Done, nothing asks any more", async () => {
  const { user } = await openNewToken();
  await user.click(screen.getByRole("button", { name: "Done" }));
  expect(reloadIsAllowed()).toBe(true);
  await user.click(screen.getByRole("link", { name: "Members" }));
  expect(await screen.findByRole("cell", { name: "Bob" })).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Sign out" }));
  expect(await screen.findByLabelText("Password")).toBeVisible();
});

test.each([false, true])(
  "an expired session goes to sign-in although a token is shown (question open: %s)",
  async (asking) => {
    const { user, handlers, queryClient } = await openNewToken();
    if (asking) {
      await user.click(screen.getByRole("link", { name: "Members" }));
      await screen.findByRole("dialog");
    }
    handlers["GET /api/v1/projects"] = EXPIRED;
    await act(() => queryClient.invalidateQueries({ queryKey: ["projects"] }));
    expect(await screen.findByText(/session has expired/)).toBeVisible();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.queryByText(/not saved/)).not.toBeInTheDocument();
  },
);

test.each(["change first", "loading first"])(
  "a change refused by an expired session is reported as not saved (%s)",
  async (order) => {
    let refuseChange = () => {};
    const { calls, handlers } = fakeApi({
      ...API,
      "PATCH /api/v1/projects/1/members/2": () =>
        new Promise((resolve) => {
          refuseChange = () => resolve(EXPIRED);
        }),
      "POST /api/v1/auth/login": { body: { access_token: "new", user: ANA } },
    });
    const { user, queryClient } = openApp("/p/web/members", ANA);
    await user.selectOptions(await screen.findByLabelText("Role of Bob"), "QA lead");
    await user.click(screen.getByRole("button", { name: "Save role of Bob" }));
    handlers["GET /api/v1/projects"] = EXPIRED;
    const load = () => act(() => queryClient.invalidateQueries({ queryKey: ["projects"] }));
    if (order === "loading first") {
      await load();
      expect(await screen.findByText(/Sign in again to go on/)).toBeVisible();
    }
    await act(async () => refuseChange());
    expect(await screen.findByText(/your last change was not saved/)).toBeVisible();

    handlers["GET /api/v1/projects"] = API["GET /api/v1/projects"];
    const signIn = handlers["POST /api/v1/auth/login"];
    handlers["POST /api/v1/auth/login"] = apiError(401, "Wrong email or password.");
    await user.type(screen.getByLabelText("Email"), "ana@example.com");
    await user.type(screen.getByLabelText("Password"), "wrong{Enter}");
    expect(await screen.findByText("Wrong email or password.")).toBeVisible();
    expect(screen.getByText(/your last change was not saved/)).toBeVisible();
    handlers["POST /api/v1/auth/login"] = signIn ?? "never";
    await user.clear(screen.getByLabelText("Password"));
    await user.type(screen.getByLabelText("Password"), "right{Enter}");
    expect(await screen.findByLabelText("Role of Bob")).toHaveValue("viewer");
    expect(calls.filter(({ call }) => call.startsWith("PATCH"))).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    await screen.findByLabelText("Password");
    expect(screen.queryByText(/not saved/)).not.toBeInTheDocument();
  },
);
