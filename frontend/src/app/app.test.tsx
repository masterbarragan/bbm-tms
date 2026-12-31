import { act, screen, waitFor, within } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { ANA, ROOT, apiError, expectAccessible, fakeApi, openApp } from "../test/app";

const WEB = { id: 1, name: "Web shop", slug: "web", role: "admin" };
const APP = { id: 2, name: "Mobile app", slug: "app", role: "viewer" };
const MEMBERS_WEB = [{ user_id: 1, email: "ana@example.com", name: "Ana", role: "admin" }];
const MEMBERS_APP = [
  { user_id: 1, email: "ana@example.com", name: "Ana", role: "viewer" },
  { user_id: 5, email: "leo@example.com", name: "Leo", role: "admin" },
];
const API = {
  "GET /api/v1/projects": { body: [WEB, APP] },
  "GET /api/v1/projects/1/members": { body: MEMBERS_WEB },
  "GET /api/v1/projects/2/members": { body: MEMBERS_APP },
  "GET /api/v1/projects/1/tokens": { body: [] },
  "GET /api/v1/projects/2/test-cases/search?archived=false&limit=50": {
    body: { items: [], total: 0, next_cursor: null },
  },
};

test("a signed-out visitor signs in and lands on the page they asked for", async () => {
  const { calls } = fakeApi({
    ...API,
    "POST /api/v1/auth/login": (body) =>
      (body as { password: string }).password === "right"
        ? { body: { access_token: "abc", user: ANA } }
        : apiError(401, "Wrong email or password."),
  });
  const { user, container, router } = openApp("/p/app/members");
  await user.type(await screen.findByLabelText("Email"), "ana@example.com");
  await expectAccessible(container);
  await user.type(screen.getByLabelText("Password"), "wrong{Enter}");
  expect(await screen.findByRole("alert")).toHaveTextContent("Wrong email or password.");
  await user.clear(screen.getByLabelText("Password"));
  await user.type(screen.getByLabelText("Password"), "right{Enter}");
  expect(await screen.findByRole("cell", { name: "Leo" })).toBeVisible();
  expect(router.state.location.pathname).toBe("/p/app/members");
  expect(calls.at(-1)?.token).toBe("Bearer abc");
});

test("an expired session leads to sign-in with an explanation", async () => {
  const { handlers } = fakeApi(API);
  const { router, queryClient } = openApp("/p/web/members", ANA);
  await screen.findByRole("cell", { name: "Ana" });
  handlers["GET /api/v1/projects"] = apiError(401, "Your session has expired.");
  await act(() => queryClient.invalidateQueries());
  expect(await screen.findByText(/session has expired/)).toBeVisible();
  expect(router.state.location.state).toEqual({ from: "/p/web/members" });
  expect(sessionStorage.length).toBe(0);
});

test("signing out leaves none of the user's data behind", async () => {
  fakeApi(API);
  const { user, queryClient } = openApp("/p/web/members", ANA);
  await screen.findByRole("cell", { name: "Ana" });
  await user.click(screen.getByRole("button", { name: "Sign out" }));
  expect(await screen.findByLabelText("Password")).toBeVisible();
  expect(screen.queryByText(/expired/)).not.toBeInTheDocument();
  const keys = queryClient.getQueryCache().getAll().map((query) => query.queryKey[0]);
  expect(keys).toEqual(["health"]);
});

test("switching project keeps the page and shows the other project's data and rights", async () => {
  fakeApi(API);
  const { user, router } = openApp("/p/web/tokens", ANA);
  expect(await screen.findByText("No tokens yet")).toBeVisible();
  const nav = screen.getByRole("navigation", { name: "Main" });
  expect(within(nav).getByRole("link", { name: "API tokens" })).toBeVisible();

  await user.selectOptions(screen.getByLabelText("Project"), "Mobile app");
  expect(await screen.findByText(/Only project admins can manage/)).toBeVisible();
  expect(router.state.location.pathname).toBe("/p/app/tokens");
  expect(within(nav).queryByRole("link", { name: "API tokens" })).not.toBeInTheDocument();

  await user.click(within(nav).getByRole("link", { name: "Members" }));
  expect(await screen.findByRole("cell", { name: "Leo" })).toBeVisible();
});

test("the last project opens again at the next visit", async () => {
  fakeApi(API);
  localStorage.setItem("tms.last-project", "app");
  const { router } = openApp("/", ANA);
  expect(await screen.findByText("No test cases yet")).toBeVisible();
  expect(router.state.location.pathname).toBe("/p/app/cases");
});

test("a project the user is not in looks like one that does not exist", async () => {
  fakeApi(API);
  openApp("/p/secret/members", ANA);
  expect(await screen.findByText("Project not found")).toBeVisible();
});

test("a sleeping server is explained, and the app opens once it answers", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const { handlers } = fakeApi({ ...API, "GET /health": "offline" });
  openApp("/p/web/members", ANA);
  expect(await screen.findByText("Connecting to the server")).toBeVisible();
  await act(() => vi.advanceTimersByTimeAsync(3100));
  expect(screen.getByText(/Waking it can take a minute/)).toBeVisible();
  handlers["GET /health"] = { body: { status: "ok" } };
  await act(() => vi.advanceTimersByTimeAsync(10_000));
  expect(await screen.findByRole("cell", { name: "Ana" })).toBeVisible();
});

test("a server that stays down gives an error with a way to retry", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const { handlers } = fakeApi({ ...API, "GET /health": "offline" });
  const { user } = openApp("/p/web/members", ANA);
  await screen.findByText("Connecting to the server");
  await act(() => vi.advanceTimersByTimeAsync(45_000));
  expect(screen.getByText("Connecting to the server")).toBeVisible();
  await act(() => vi.advanceTimersByTimeAsync(90_000));
  expect(await screen.findByRole("alert")).toHaveTextContent("The server did not answer");
  handlers["GET /health"] = { body: { status: "ok" } };
  await user.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("cell", { name: "Ana" })).toBeVisible();
});

test("a list that fails to load can be retried", async () => {
  const { handlers } = fakeApi({
    ...API,
    "GET /api/v1/projects/1/members": apiError(500, "Something broke."),
  });
  const { user } = openApp("/p/web/members", ANA);
  expect(await screen.findByRole("alert")).toHaveTextContent("Something broke.");
  handlers["GET /api/v1/projects/1/members"] = { body: MEMBERS_WEB };
  await user.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("cell", { name: "Ana" })).toBeVisible();
});

test("only a superadmin sees user management and project creation", async () => {
  fakeApi({ ...API, "GET /api/v1/users": { body: [ROOT] } });
  const first = openApp("/projects", ANA);
  await screen.findByRole("link", { name: "Web shop" });
  await expectAccessible(first.container);
  expect(screen.queryByRole("link", { name: "Users" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "New project" })).not.toBeInTheDocument();
  await act(() => first.router.navigate("/users"));
  expect(await screen.findByText("Only superadmins can manage users")).toBeVisible();
  first.unmount();

  const second = openApp("/projects", ROOT);
  await second.user.click(await screen.findByRole("link", { name: "Users" }));
  expect(await screen.findByRole("cell", { name: "root@example.com" })).toBeVisible();
  await expectAccessible(second.container);
});

test("a superadmin creates a project and goes to it", async () => {
  const projects = [WEB];
  const { calls } = fakeApi({
    ...API,
    "GET /api/v1/projects": () => ({ body: projects }),
    "POST /api/v1/projects": () => {
      const created = { id: 2, name: "Mobile app", slug: "mobile-app", role: "admin" };
      projects.push(created);
      return { status: 201, body: created };
    },
  });
  const { user, router, container } = openApp("/projects", ROOT);
  await user.click(await screen.findByRole("button", { name: "New project" }));
  await user.type(screen.getByLabelText("Name"), "  Mobile & App!");
  expect(screen.getByLabelText("Slug")).toHaveValue("mobile-app");
  await expectAccessible(container);
  await user.click(screen.getByRole("button", { name: "Create project" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/p/mobile-app/cases"));
  expect(calls.find((c) => c.call === "POST /api/v1/projects")?.body).toEqual({
    name: "  Mobile & App!",
    slug: "mobile-app",
  });
});

test("an open page keeps trying as long as it says, and never repeats a change", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const { calls, handlers } = fakeApi({
    ...API,
    "GET /api/v1/projects/2/members": "offline",
    "POST /api/v1/projects/1/members": "offline",
  });
  const { user } = openApp("/p/web/members", ANA);
  await user.type(await screen.findByLabelText("Email"), "bob@example.com{Enter}");
  expect(await screen.findByRole("alert")).toHaveTextContent("The server did not answer");

  await user.selectOptions(screen.getByLabelText("Project"), "Mobile app");
  await screen.findByText("Loading members");
  await act(() => vi.advanceTimersByTimeAsync(55_000));
  expect(screen.getByText(/Waking it can take a minute/)).toBeVisible();
  handlers["GET /api/v1/projects/2/members"] = { body: MEMBERS_APP };
  await act(() => vi.advanceTimersByTimeAsync(11_000));
  expect(await screen.findByRole("cell", { name: "Leo" })).toBeVisible();
  expect(calls.filter((c) => c.call.startsWith("POST"))).toHaveLength(1);
});

test("every page sets its own title, also when going back leads to sign-in", async () => {
  fakeApi(API);
  const { user, router } = openApp("/p/web/members", ANA);
  await screen.findByRole("cell", { name: "Ana" });
  expect(document.title).toBe("Members - BBM TMS");
  await act(() => router.navigate("/nope"));
  expect(document.title).toBe("Page not found - BBM TMS");
  await act(() => router.navigate("/p/secret"));
  expect(document.title).toBe("Project not found - BBM TMS");
  await act(() => router.navigate("/p/web/members"));
  await user.click(screen.getByRole("button", { name: "Sign out" }));
  await waitFor(() => expect(document.title).toBe("Sign in - BBM TMS"));
  // On Back, the tab keeps that history entry's old title unless the document's
  // title really changes. Setting the text it already has does not count.
  const setTitle = vi.spyOn(Document.prototype, "title", "set");
  await act(() => router.navigate(-1));
  await waitFor(() => expect(setTitle.mock.calls.flat()).toEqual(["", "Sign in - BBM TMS"]));
  expect(router.state.location.pathname).toBe("/login");
});
