import { act, screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { ROOT, fakeApi, openApp } from "../test/app";

/** Every list loads once. The reload after a change never comes back. */
const once = (body: unknown) => {
  let loads = 0;
  return () => (++loads === 1 ? { body } : "never" as const);
};
const WEB = { id: 1, name: "Web shop", slug: "web", role: "admin" };
const root = { user_id: 9, email: "root@example.com", name: "Root", role: "admin" };
const bob = { user_id: 2, email: "bob@example.com", name: "Bob", role: "viewer" };
const token = { id: 7, name: "ci", kind: "ci", role: "viewer", created_by: "Root", created_at: "2026-12-28T10:00:00Z", revoked_at: null };

test("member changes show at once, however slow the reload is", async () => {
  let finishPatch = () => {};
  const { calls } = fakeApi({
    "GET /api/v1/projects": once([WEB]),
    "GET /api/v1/projects/1/members": once([root]),
    "POST /api/v1/projects/1/members": { status: 201, body: bob },
    "PATCH /api/v1/projects/1/members/2": () =>
      new Promise((resolve) => {
        finishPatch = () => resolve({ body: { ...bob, role: "qa_lead" } });
      }),
    "DELETE /api/v1/projects/1/members/2": { status: 204 },
  });
  const { user } = openApp("/p/web/members", ROOT);
  await user.type(await screen.findByLabelText("Email"), "bob@example.com{Enter}");
  expect(await screen.findByText("Bob was added.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Add member" })).toBeEnabled();

  const role = screen.getByLabelText("Role of Bob");
  await user.selectOptions(role, "QA lead");
  const save = screen.getByRole("button", { name: "Save role of Bob" });
  await user.click(save);
  // While it saves, no other choice can be made and get lost.
  await waitFor(() => expect(role).toBeDisabled());
  // jsdom leaves the focus on a disabled button. Browsers do not.
  expect(save).toBeEnabled();
  expect(save).toHaveAttribute("aria-disabled", "true");
  expect(save).toHaveFocus();
  await act(async () => finishPatch());
  await waitFor(() => expect(save).not.toBeInTheDocument());
  expect(role).toBeEnabled();
  expect(role).toHaveValue("qa_lead");
  await waitFor(() => expect(role).toHaveFocus());
  expect(calls.filter((c) => c.call.startsWith("PATCH"))).toHaveLength(1);

  await user.click(screen.getByRole("button", { name: "Remove Bob" }));
  await user.click(screen.getByRole("button", { name: "Remove member" }));
  await waitFor(() => expect(role).not.toBeInTheDocument());
  await waitFor(() => expect(screen.getByRole("main")).toHaveFocus());
});

test("giving up your own admin role shows at once", async () => {
  fakeApi({
    "GET /api/v1/projects": once([WEB]),
    "GET /api/v1/projects/1/members": once([root, { ...bob, role: "admin" }]),
    "PATCH /api/v1/projects/1/members/9": { body: { ...root, role: "viewer" } },
  });
  const { user } = openApp("/p/web/members", ROOT);
  await user.selectOptions(await screen.findByLabelText("Role of Root"), "Viewer");
  await user.click(screen.getByRole("button", { name: "Save role of Root" }));
  await user.click(screen.getByRole("button", { name: "Change my role" }));
  expect(await screen.findByRole("cell", { name: "Viewer" })).toBeVisible();
  expect(screen.queryByRole("button", { name: "Add member" })).not.toBeInTheDocument();
  // No notice for a change the user just confirmed.
  expect(screen.queryByText(/Your role in/)).not.toBeInTheDocument();
});

test("leaving a project is confirmed on the projects page, never as an error", async () => {
  fakeApi({
    "GET /api/v1/projects": once([WEB]),
    "GET /api/v1/projects/1/members": once([root, { ...bob, role: "admin" }]),
    "DELETE /api/v1/projects/1/members/9": { status: 204 },
  });
  const { user, router, container } = openApp("/p/web/members", ROOT);
  await user.click(await screen.findByRole("button", { name: "Remove Root" }));
  const seen: string[] = [];
  const observer = new MutationObserver(() => seen.push(container.textContent));
  observer.observe(container, { childList: true, subtree: true, characterData: true });
  await user.click(screen.getByRole("button", { name: "Leave project" }));
  expect(await screen.findByText("You left Web shop.")).toBeVisible();
  expect(await screen.findByRole("heading", { name: "You are not in any project" })).toBeVisible();
  expect(router.state.location.pathname).toBe("/projects");
  await waitFor(() => expect(screen.getByRole("main")).toHaveFocus());
  observer.disconnect();
  expect(seen.length).toBeGreaterThan(0);
  expect(seen.filter((text) => /not found|no longer a member/.test(text))).toEqual([]);
});

test("token changes show at once", async () => {
  fakeApi({
    "GET /api/v1/projects": once([WEB]),
    "GET /api/v1/projects/1/tokens": once([]),
    "POST /api/v1/projects/1/tokens": { status: 201, body: { ...token, token: "tms_secret" } },
    "DELETE /api/v1/projects/1/tokens/7": { status: 204 },
  });
  const { user, queryClient } = openApp("/p/web/tokens", ROOT);
  await user.type(await screen.findByLabelText("Name"), "ci{Enter}");
  expect(await screen.findByRole("cell", { name: "Active" })).toBeVisible();
  expect(JSON.stringify(queryClient.getQueryData(["project", 1, "tokens"]))).not.toContain("tms_");
  await user.click(screen.getByRole("button", { name: "Revoke ci" }));
  await user.click(screen.getByRole("button", { name: "Revoke token" }));
  expect(await screen.findByRole("cell", { name: /^Revoked/ })).toBeVisible();
});

test("a new user and a new project show at once", async () => {
  fakeApi({
    "GET /api/v1/projects": once([WEB]),
    "GET /api/v1/users": once([ROOT]),
    "POST /api/v1/users": { status: 201, body: { ...ROOT, id: 10, name: "Bob", email: "bob@example.com" } },
    "POST /api/v1/projects": { status: 201, body: { id: 2, name: "App", slug: "app", role: "admin" } },
    "GET /api/v1/projects/2/test-cases/search?archived=false&limit=50": {
      body: { items: [], total: 0, next_cursor: null },
    },
  });
  const { user } = openApp("/users", ROOT);
  await user.click(await screen.findByRole("button", { name: "New user" }));
  const dialog = within(screen.getByRole("dialog"));
  await user.type(dialog.getByLabelText("Name"), "Bob");
  await user.type(dialog.getByLabelText("Email"), "bob@example.com");
  await user.type(dialog.getByLabelText("Password"), "a long password{Enter}");
  expect(await screen.findByRole("cell", { name: "bob@example.com" })).toBeVisible();

  await user.click(screen.getByRole("link", { name: "Projects" }));
  await user.click(await screen.findByRole("button", { name: "New project" }));
  await user.type(screen.getByLabelText("Name"), "App{Enter}");
  expect(await screen.findByText("No test cases yet")).toBeVisible();
  expect(screen.getByLabelText("Project")).toHaveValue("app");
});
