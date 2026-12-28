import { screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { ANA, apiError, expectAccessible, fakeApi, openApp } from "../../test/app";

const BASE = "/api/v1/projects/1/members";
const ana = { user_id: 1, email: "ana@example.com", name: "Ana", role: "admin" };
const bob = { user_id: 2, email: "bob@example.com", name: "Bob", role: "viewer" };
const project = (role: string) => ({
  "GET /api/v1/projects": { body: [{ id: 1, name: "Web shop", slug: "web", role }] },
});

test("someone who is not an admin can look but not change", async () => {
  fakeApi({ ...project("qa_lead"), [`GET ${BASE}`]: { body: [ana, bob] } });
  openApp("/p/web/members", ANA);
  expect(await screen.findByRole("cell", { name: "Viewer" })).toBeVisible();
  const main = screen.getByRole("main");
  expect(within(main).queryByRole("button")).not.toBeInTheDocument();
  expect(within(main).queryByRole("combobox")).not.toBeInTheDocument();
});

test("an admin adds, changes and removes a member", async () => {
  let members = [ana];
  const { calls } = fakeApi({
    ...project("admin"),
    [`GET ${BASE}`]: () => ({ body: members }),
    [`POST ${BASE}`]: () => {
      members = [ana, bob];
      return { status: 201, body: bob };
    },
    [`PATCH ${BASE}/2`]: () => {
      members = [ana, { ...bob, role: "qa_lead" }];
      return { body: members[1] };
    },
    [`DELETE ${BASE}/2`]: () => {
      members = [ana];
      return { status: 204 };
    },
  });
  const { user, container } = openApp("/p/web/members", ANA);
  await user.type(await screen.findByLabelText("Email"), "bob@example.com");
  await user.selectOptions(screen.getByLabelText("Role"), "Viewer");
  await user.click(screen.getByRole("button", { name: "Add member" }));

  const role = await screen.findByLabelText("Role of Bob");
  expect(role).toHaveValue("viewer");
  await expectAccessible(container);
  // Passing over a role, as arrow keys do, must not send anything.
  await user.selectOptions(role, "Admin");
  await user.selectOptions(role, "QA lead");
  expect(calls.some((c) => c.call.startsWith("PATCH"))).toBe(false);
  await expectAccessible(container);
  role.focus();
  await user.tab();
  expect(screen.getByRole("button", { name: "Save role of Bob" })).toHaveFocus();
  await user.keyboard("{Enter}");
  await waitFor(() =>
    expect(screen.queryByRole("button", { name: "Save role of Bob" })).not.toBeInTheDocument(),
  );
  expect(role).toHaveValue("qa_lead");
  await waitFor(() => expect(role).toHaveFocus());

  await user.click(screen.getByRole("button", { name: "Remove Bob" }));
  expect(screen.getByText(/API tokens they created keep working/)).toBeVisible();
  expect(screen.getByText(/can add them again later/)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Remove member" }));
  await waitFor(() => expect(screen.queryByText("bob@example.com")).not.toBeInTheDocument());
  expect(calls.filter((c) => !c.call.startsWith("GET")).map((c) => [c.call, c.body])).toEqual([
    [`POST ${BASE}`, { email: "bob@example.com", role: "viewer" }],
    [`PATCH ${BASE}/2`, { role: "qa_lead" }],
    [`DELETE ${BASE}/2`, undefined],
  ]);
});

test("a refused change shows the reason and the real value", async () => {
  fakeApi({
    ...project("admin"),
    [`GET ${BASE}`]: { body: [ana] },
    [`PATCH ${BASE}/1`]: apiError(409, "A project needs at least one admin."),
    [`POST ${BASE}`]: apiError(422, "Some fields are not valid.", [
      { field: "email", message: "Not an email." },
    ]),
  });
  const { user } = openApp("/p/web/members", ANA);
  await user.selectOptions(await screen.findByLabelText("Role of Ana"), "Viewer");
  await user.click(screen.getByRole("button", { name: "Save role of Ana" }));
  await user.click(screen.getByRole("button", { name: "Change my role" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("at least one admin");
  await waitFor(() => expect(screen.getByLabelText("Role of Ana")).toHaveValue("admin"));

  await user.type(screen.getByLabelText("Email"), "x@y.zz");
  await user.click(screen.getByRole("button", { name: "Add member" }));
  await waitFor(() => expect(screen.getByLabelText("Email")).toBeInvalid());
  expect(screen.getByLabelText("Email")).toHaveAccessibleDescription("Not an email.");
});

test("changing your own role needs a confirmation, and then the controls go", async () => {
  let role = "admin";
  const { calls } = fakeApi({
    "GET /api/v1/projects": () => ({ body: [{ id: 1, name: "Web shop", slug: "web", role }] }),
    [`GET ${BASE}`]: () => ({ body: [{ ...ana, role }, { ...bob, role: "admin" }] }),
    [`PATCH ${BASE}/1`]: () => {
      role = "qa_lead";
      return { body: { ...ana, role } };
    },
  });
  const { user } = openApp("/p/web/members", ANA);
  const change = async () => {
    await user.selectOptions(await screen.findByLabelText("Role of Ana"), "QA lead");
    await user.click(screen.getByRole("button", { name: "Save role of Ana" }));
    expect(screen.getByRole("dialog", { name: "Change your own role?" })).toBeVisible();
  };
  await change();
  await user.click(screen.getByRole("button", { name: "Cancel" }));
  expect(screen.getByLabelText("Role of Ana")).toHaveValue("admin");
  expect(calls.some((c) => c.call.startsWith("PATCH"))).toBe(false);

  await change();
  await user.click(screen.getByRole("button", { name: "Change my role" }));
  await waitFor(() => expect(screen.queryByRole("button", { name: "Add member" })).toBeNull());
  expect(screen.getByRole("cell", { name: "QA lead" })).toBeVisible();
});

test("leaving a project talks to the person who leaves", async () => {
  fakeApi({ ...project("admin"), [`GET ${BASE}`]: { body: [ana, bob] } });
  const { user } = openApp("/p/web/members", ANA);
  await user.click(await screen.findByRole("button", { name: "Remove Ana" }));
  const dialog = screen.getByRole("dialog", { name: "Leave this project?" });
  expect(dialog).toHaveTextContent("An admin can add you again later.");
  expect(dialog).toHaveTextContent("API tokens you created keep working");
});

test("adding an unknown person does not look like losing the project", async () => {
  fakeApi({
    ...project("admin"),
    [`GET ${BASE}`]: { body: [ana] },
    [`POST ${BASE}`]: apiError(404, "No user has this email."),
  });
  const { user, queryClient } = openApp("/p/web/members", ANA);
  await user.type(await screen.findByLabelText("Email"), "ghost@example.com{Enter}");
  expect(await screen.findByRole("alert")).toHaveTextContent("No user has this email.");
  await waitFor(() => expect(queryClient.isFetching()).toBe(0));
  expect(screen.getByLabelText("Email")).toHaveValue("ghost@example.com");
  expect(screen.queryByText("Project not found")).not.toBeInTheDocument();
});
