import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { expect, test } from "vitest";
import { ANA, apiError, expectAccessible, fakeApi, openApp } from "../../test/app";

const BASE = "/api/v1/projects/1/tokens";
const SECRET = "tms_only-shown-once";
const token = {
  id: 7,
  name: "gitlab-ci",
  kind: "ci",
  role: "qa_engineer",
  created_by: "Zoe",
  created_at: "2026-12-28T10:00:00Z",
  revoked_at: null as string | null,
};

test("a new token is shown once, then gone, and can be revoked", async () => {
  let tokens: (typeof token)[] = [];
  const { calls } = fakeApi({
    "GET /api/v1/projects": { body: [{ id: 1, name: "Web shop", slug: "web", role: "admin" }] },
    [`GET ${BASE}`]: () => ({ body: tokens }),
    [`POST ${BASE}`]: () => {
      tokens = [token];
      return { status: 201, body: { ...token, token: SECRET } };
    },
    [`DELETE ${BASE}/7`]: () => {
      tokens = [{ ...token, revoked_at: "2026-12-28T11:00:00Z" }];
      return { status: 204 };
    },
  });
  const { user, container, queryClient } = openApp("/p/web/tokens", ANA);
  await user.type(await screen.findByLabelText("Name"), "gitlab-ci");
  await user.click(screen.getByRole("button", { name: "Create token" }));
  expect(calls.find((c) => c.call === `POST ${BASE}`)?.body).toEqual({
    name: "gitlab-ci",
    kind: "ci",
    role: "qa_engineer",
  });

  expect(await screen.findByLabelText("Token")).toHaveValue(SECRET);
  expect(screen.getByRole("heading", { name: /Copy the token/ })).toHaveFocus();
  await expectAccessible(container);
  await user.click(screen.getByRole("button", { name: "Copy" }));
  expect(await screen.findByText("Copied.")).toBeVisible();
  expect(await navigator.clipboard.readText()).toBe(SECRET);

  await user.click(screen.getByRole("button", { name: "Done" }));
  expect(container.innerHTML).not.toContain(SECRET);
  const kept = [
    ...queryClient.getQueryCache().getAll().map((query) => query.state.data),
    ...queryClient.getMutationCache().getAll().map((mutation) => mutation.state.data),
    { ...localStorage, ...sessionStorage },
  ];
  expect(JSON.stringify(kept)).not.toContain(SECRET);

  expect(await screen.findByRole("cell", { name: "Zoe" })).toBeVisible();
  await user.click(await screen.findByRole("button", { name: "Revoke gitlab-ci" }));
  await user.click(screen.getByRole("button", { name: "Revoke token" }));
  expect(await screen.findByText(/^Revoked/)).toBeVisible();
  await waitFor(() =>
    expect(screen.queryByRole("button", { name: "Revoke gitlab-ci" })).not.toBeInTheDocument(),
  );
  await waitFor(() => expect(screen.getByRole("main")).toHaveFocus());
});

const WEB = { id: 1, name: "Web shop", slug: "web", role: "admin" };

test("a double click creates one token", async () => {
  const { calls } = fakeApi({
    "GET /api/v1/projects": { body: [WEB] },
    [`GET ${BASE}`]: { body: [] },
    [`POST ${BASE}`]: { status: 201, body: { ...token, token: SECRET } },
  });
  const { user } = openApp("/p/web/tokens", ANA);
  await user.type(await screen.findByLabelText("Name"), "gitlab-ci");
  // Both clicks arrive before React can disable the button.
  const button = screen.getByRole("button", { name: "Create token" });
  act(() => {
    fireEvent.click(button);
    fireEvent.click(button);
  });
  expect(await screen.findByLabelText("Token")).toHaveValue(SECRET);
  expect(calls.filter((c) => c.call === `POST ${BASE}`)).toHaveLength(1);
});

test("a double click on a confirmation confirms once, and a failed one can be repeated", async () => {
  const { calls, handlers } = fakeApi({
    "GET /api/v1/projects": { body: [WEB] },
    [`GET ${BASE}`]: { body: [token] },
    [`DELETE ${BASE}/7`]: apiError(500, "Something broke."),
  });
  const { user } = openApp("/p/web/tokens", ANA);
  await user.click(await screen.findByRole("button", { name: "Revoke gitlab-ci" }));
  const button = screen.getByRole("button", { name: "Revoke token" });
  act(() => {
    fireEvent.click(button);
    fireEvent.click(button);
  });
  expect(await screen.findByRole("alert")).toHaveTextContent("Something broke.");
  const deletes = () => calls.filter((c) => c.call.startsWith("DELETE")).length;
  expect(deletes()).toBe(1);
  handlers[`DELETE ${BASE}/7`] = { status: 204 };
  await user.click(button);
  await waitFor(() => expect(button).not.toBeInTheDocument());
  expect(deletes()).toBe(2);
});

test("after a demotion, the first refusal takes the admin controls away", async () => {
  const { handlers } = fakeApi({
    "GET /api/v1/projects": { body: [WEB] },
    [`GET ${BASE}`]: { body: [token] },
  });
  const { user } = openApp("/p/web/tokens", ANA);
  await user.type(await screen.findByLabelText("Name"), "second");
  handlers["GET /api/v1/projects"] = { body: [{ ...WEB, role: "viewer" }] };
  handlers[`GET ${BASE}`] = apiError(403, "This needs the admin role.");
  handlers[`POST ${BASE}`] = apiError(403, "This needs the admin role.");
  await user.click(screen.getByRole("button", { name: "Create token" }));
  expect(await screen.findByText(/Only project admins can manage/)).toBeVisible();
  expect(screen.queryByRole("link", { name: "API tokens" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /token/i })).not.toBeInTheDocument();
});

test("after being removed, the project and its forms disappear", async () => {
  const other = { id: 2, name: "Mobile app", slug: "app", role: "viewer" };
  const gone = apiError(404, "Project not found.");
  const { handlers } = fakeApi({
    "GET /api/v1/projects": { body: [WEB, other] },
    [`GET ${BASE}`]: gone,
  });
  // The list of projects is slow to arrive again: no form may show meanwhile.
  let loads = 0;
  handlers["GET /api/v1/projects"] = () => (++loads === 1 ? { body: [WEB, other] } : "never");
  const { queryClient } = openApp("/p/web/tokens", ANA);
  expect(await screen.findByRole("alert")).toHaveTextContent("Project not found.");
  expect(loads).toBe(2);
  expect(screen.queryByRole("button", { name: "Create token" })).not.toBeInTheDocument();

  handlers["GET /api/v1/projects"] = { body: [other] };
  act(() => void queryClient.refetchQueries({ queryKey: ["projects"] }, { cancelRefetch: true }));
  expect(await screen.findByRole("heading", { name: "Project not found" })).toBeVisible();
  expect(screen.queryByRole("option", { name: "Web shop" })).not.toBeInTheDocument();
});

test("a badly formed token name says what a good one looks like", async () => {
  const { calls } = fakeApi({
    "GET /api/v1/projects": { body: [{ id: 1, name: "Web shop", slug: "web", role: "admin" }] },
    [`GET ${BASE}`]: { body: [] },
  });
  const { user } = openApp("/p/web/tokens", ANA);
  const name = await screen.findByLabelText("Name");
  await user.type(name, "Gitlab CI{Enter}");
  expect(
    screen.getByText("Use small letters, numbers and single hyphens, such as web-shop."),
  ).toBeVisible();
  expect(name).toHaveFocus();
  expect(calls.some(({ call }) => call.startsWith("POST"))).toBe(false);
});
