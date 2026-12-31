import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import type { UserEvent } from "@testing-library/user-event";
import { expect, test } from "vitest";
import { expireSession, type User } from "../../lib/session";
import { apiError, expectAccessible, fakeApi, NOT_REVIEWED, openApp } from "../../test/app";

const MIA: User = { id: 3, email: "mia@example.com", name: "Mia", is_superadmin: false };
const step = (action: string, data = "", expected = "") => ({ action, data, expected });
const SIGN_IN = {
  id: 4,
  name: "Sign in as a customer",
  steps: [step("Open the shop"), step("Select Sign in", "", "It asks"), step("Enter the password")],
  step_count: 3,
  case_count: 2,
  was_used: true,
  is_archived: false,
  revision: 1,
  created_by: "Leo",
  created_at: "2026-12-29T10:00:00Z",
  updated_by: "Leo",
  updated_at: "2026-12-29T10:00:00Z",
};
const USE = { shared_step_id: 4, name: SIGN_IN.name, steps: SIGN_IN.steps };
const CASE = {
  key: "TC-1",
  title: "Pay",
  preconditions: "",
  steps: [step("First"), step("Last")] as unknown[],
  priority: "high",
  kind: "manual",
  status: "active",
  tags: [],
  is_archived: false,
  version: 1,
  revision: 1,
  created_by: "Mia",
  created_at: SIGN_IN.created_at,
  updated_by: "Mia",
  updated_at: SIGN_IN.created_at,
  review: NOT_REVIEWED,
};
const CASES = "/api/v1/projects/1/test-cases";
const URL = "/api/v1/projects/1/shared-steps";
const LIST = `GET ${URL}?archived=false&limit=50`;
const ARCHIVE = `GET ${URL}?archived=true&limit=50`;
const USED = `GET ${URL}/4/cases?limit=50`;
const page = (items: unknown[], total = items.length, next_cursor: string | null = null) => ({
  body: { items, total, next_cursor },
});
const using = (key: string, is_archived = false) => ({ key, title: `Title of ${key}`, is_archived });
const api = (role = "qa_engineer") => ({
  "GET /api/v1/projects": { body: [{ id: 1, name: "Web shop", slug: "web", role }] },
  "GET /api/v1/projects/1/tags": { body: [] },
  [LIST]: page([SIGN_IN]),
  [ARCHIVE]: page([]),
  [`GET ${URL}/4`]: { body: SIGN_IN },
  [USED]: page([using("TC-2"), using("TC-1", true)]),
  [`GET ${CASES}/TC-1`]: { body: CASE },
  [`GET ${CASES}/TC-1/versions`]: { body: [] },
});
const button = (name: string | RegExp) => screen.getByRole("button", { name });
const press = async (user: UserEvent, name: string | RegExp) => {
  act(() => button(name).focus());
  await user.keyboard("{Enter}");
};
const sent = (calls: { call: string; body: unknown }[], method: string) =>
  calls.filter(({ call }) => call.startsWith(method)).map(({ body }) => body);
const legends = () =>
  screen.getAllByRole("group").map((group) => group.querySelector("legend")?.textContent);
const actions = () =>
  screen.getAllByLabelText("Action").map((box) => (box as HTMLTextAreaElement).value);

/** An answer that arrives when the test says so. */
function later(body: unknown, status = 200) {
  let answer = () => {};
  const reply = new Promise<{ status: number; body: unknown }>((resolve) => {
    answer = () => resolve({ status, body });
  });
  return { handler: () => reply, arrive: () => act(async () => answer()) };
}

// The library

test("AC1: a new shared step gets its own page, and is used in 0 cases", async () => {
  const made = { ...SIGN_IN, case_count: 0, was_used: false };
  const { calls } = fakeApi({
    ...api(),
    [LIST]: page([]),
    [`POST ${URL}`]: { status: 201, body: made },
    [`GET ${URL}/4`]: { body: made },
    [USED]: page([]),
  });
  const { user, container, router } = openApp("/p/web", MIA);
  await user.click(await screen.findByRole("link", { name: "Shared steps" }));
  expect(await screen.findByText(/such as\s+“Sign in as a customer”/)).toBeVisible();
  await expectAccessible(container);
  await user.click(screen.getByRole("link", { name: "New shared step" }));
  await user.type(screen.getByLabelText("Name"), SIGN_IN.name);
  await user.type(screen.getByLabelText("Action"), "Open the shop");
  await press(user, "Add step");
  await user.keyboard("Select Sign in");
  await press(user, "Add step"); // Left empty, so it is not saved.
  expect(screen.queryByRole("button", { name: /shared step/ })).toHaveTextContent("Create");
  await expectAccessible(container);
  await user.dblClick(button("Create shared step"));

  expect(await screen.findByText("Sign in as a customer was created.")).toBeVisible();
  expect(router.state.location.pathname).toBe("/p/web/shared-steps/4");
  expect(sent(calls, "POST")).toEqual([
    { name: SIGN_IN.name, steps: [step("Open the shop"), step("Select Sign in")] },
  ]);
  expect(screen.getByText("0 cases")).toBeVisible();
  expect(await screen.findByText("Not used in any case yet")).toBeVisible();
  await waitFor(() => expect(screen.getByRole("main")).toHaveFocus());
  await expectAccessible(container);
});

test("the library lists, searches and shows more", async () => {
  const other = { ...SIGN_IN, id: 5, name: "Zoom", case_count: 0 };
  const { handlers } = fakeApi({
    ...api("viewer"),
    [LIST]: page([SIGN_IN], 2, "next"),
    [`GET ${URL}?archived=false&limit=50&cursor=next`]: apiError(500, "Broken"),
    [`GET ${URL}?archived=false&limit=50&q=nothing`]: page([]),
  });
  const { user, container, router } = openApp("/p/web/shared-steps", MIA);
  const link = await screen.findByRole("link", { name: SIGN_IN.name });
  expect(link).toHaveAttribute("href", "/p/web/shared-steps/4");
  expect(within(link.closest("tr") as HTMLElement).getAllByRole("cell")[2]).toHaveTextContent("2");
  // AC14: a viewer gets no buttons that change something.
  expect(screen.queryByRole("link", { name: "New shared step" })).not.toBeInTheDocument();
  await expectAccessible(container);
  await user.click(button("Load more"));
  await screen.findByRole("alert");
  handlers[`GET ${URL}?archived=false&limit=50&cursor=next`] = page([other], 2);
  await user.click(button("Try again"));
  expect(await screen.findByRole("link", { name: "Zoom" })).toBeVisible();
  expect(screen.getByText("Showing 2 of 2")).toBeVisible();

  await user.type(screen.getByLabelText("Search by name"), "nothing");
  expect(await screen.findByText("No shared steps match")).toBeVisible();
  expect(router.state.location.search).toBe("?q=nothing");
  await user.click(button("Clear search"));
  expect(await screen.findByRole("link", { name: "Zoom" })).toBeVisible();
  expect(screen.getByLabelText("Search by name")).toHaveValue("");
  await user.click(screen.getByRole("link", { name: "Archived" }));
  expect(await screen.findByText("No archived shared steps")).toBeVisible();
});

test("the library says that it loads, and offers another try", async () => {
  const { handlers } = fakeApi({ ...api(), [LIST]: "never" });
  const first = openApp("/p/web/shared-steps", MIA);
  expect(await screen.findByText("Loading shared steps")).toBeVisible();
  first.unmount();
  handlers[LIST] = apiError(500, "Broken");
  const { user } = openApp("/p/web/shared-steps", MIA);
  await screen.findByText("This could not be loaded");
  handlers[LIST] = page([SIGN_IN]);
  await user.click(button("Try again"));
  expect(await screen.findByRole("link", { name: SIGN_IN.name })).toBeVisible();
});

// The page of one

test("AC7: the page says where it is used, also in archived cases", async () => {
  fakeApi(api("viewer"));
  const { container } = openApp("/p/web/shared-steps/4", MIA);
  const link = await screen.findByRole("link", { name: "Title of TC-1" });
  expect(link).toHaveAttribute("href", "/p/web/cases/TC-1");
  expect(link.parentElement).toHaveTextContent("(archived)");
  expect(screen.getByRole("link", { name: "Title of TC-2" }).parentElement).not.toHaveTextContent("archived");
  for (const name of ["Archive", "Delete"]) {
    expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
  }
  expect(screen.queryByRole("link", { name: "Edit" })).not.toBeInTheDocument();
  await expectAccessible(container);
});

test.each(["4", "abc"])("a shared step that is not there (%s) leads back to the library", async (id) => {
  fakeApi({ ...api(), [`GET ${URL}/4`]: apiError(404, "Shared step not found."), [`GET ${URL}/abc`]: apiError(422, "No") });
  openApp(`/p/web/shared-steps/${id}`, MIA);
  expect(await screen.findByRole("heading", { name: "Shared step not found" })).toBeVisible();
  expect(screen.getByRole("link", { name: "All shared steps" })).toHaveAttribute("href", "/p/web/shared-steps");
});

test("AC8: a lead deletes one that was never used, and is told why another stays", async () => {
  const { handlers, calls } = fakeApi(api("qa_lead"));
  const first = openApp("/p/web/shared-steps/4", MIA);
  expect(await screen.findByText(/It cannot be deleted, because test cases use it/)).toBeVisible();
  expect(screen.queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();
  first.unmount();

  handlers[`GET ${URL}/4`] = { body: { ...SIGN_IN, case_count: 0, was_used: false } };
  handlers[USED] = page([]);
  handlers[LIST] = page([]);
  handlers[`DELETE ${URL}/4`] = { status: 204 };
  const { user, router } = openApp("/p/web/shared-steps/4", MIA);
  await user.click(await screen.findByRole("button", { name: "Delete" }));
  await user.click(button("Delete shared step"));
  expect(await screen.findByText("Sign in as a customer was deleted.")).toBeVisible();
  expect(router.state.location.pathname).toBe("/p/web/shared-steps");
  expect(sent(calls, "DELETE")).toHaveLength(1);
});

test("AC9: archiving and restoring", async () => {
  const archived = { ...SIGN_IN, is_archived: true, revision: 2 };
  const { handlers } = fakeApi({ ...api(), [`POST ${URL}/4/archive`]: { body: archived } });
  const { user, container } = openApp("/p/web/shared-steps/4", MIA);
  const archive = await screen.findByRole("button", { name: "Archive" });
  handlers[`GET ${URL}/4`] = { body: archived };
  await user.dblClick(archive);
  expect(await screen.findByText(/This shared step is archived/)).toBeVisible();
  expect(screen.queryByRole("link", { name: "Edit" })).not.toBeInTheDocument();
  await expectAccessible(container);
  const restored = { ...SIGN_IN, revision: 3 };
  handlers[`POST ${URL}/4/restore`] = { body: restored };
  handlers[`GET ${URL}/4`] = { body: restored };
  await press(user, "Restore");
  expect(await screen.findByRole("link", { name: "Edit" })).toBeVisible();
});

// The editor

test("AC3, AC5: the editor says what saving does to the cases, and the page what it did", async () => {
  const done = { ...SIGN_IN, revision: 2, updated_cases: 2 };
  const { calls } = fakeApi({ ...api(), [`PATCH ${URL}/4`]: { body: done } });
  const { user, container } = openApp("/p/web/shared-steps/4/edit", MIA);
  const name = await screen.findByLabelText("Name");
  expect(screen.getByText(/Used in 2 cases\./)).toBeVisible();
  await user.type(name, "!");
  expect(screen.getByText("The new name shows in 2 cases, without new versions.")).toBeVisible();
  await user.type(screen.getAllByLabelText("Action")[1] as HTMLElement, " now");
  expect(screen.getByText("This changes 2 cases.")).toBeVisible();
  await expectAccessible(container);
  await user.click(button("Save"));
  expect(await screen.findByText(/was saved\. 2 test cases got a new version\./)).toBeVisible();
  expect(sent(calls, "PATCH")).toEqual([
    {
      revision: 1,
      name: "Sign in as a customer!",
      steps: [SIGN_IN.steps[0], step("Select Sign in now", "", "It asks"), SIGN_IN.steps[2]],
    },
  ]);
});

test("a shared step keeps at least one step, and the first one needs an action", async () => {
  const { calls } = fakeApi(api());
  const { user } = openApp("/p/web/shared-steps/new", MIA);
  await user.type(await screen.findByLabelText("Name"), "Empty");
  expect(button("Remove step 1")).toHaveAttribute("aria-disabled", "true");
  await user.click(button("Create shared step"));
  expect(screen.getByLabelText("Action")).toHaveFocus();
  expect(screen.getByLabelText("Action")).toBeInvalid();
  expect(sent(calls, "POST")).toEqual([]);
});

test("a taken name is explained under the field, and a refused edit under the steps", async () => {
  const taken = "This project already has a shared step with this name.";
  const { handlers } = fakeApi({
    ...api(),
    [`PATCH ${URL}/4`]: apiError(409, taken, [{ field: "name", message: taken }], "conflict"),
  });
  const { user } = openApp("/p/web/shared-steps/4/edit", MIA);
  const name = await screen.findByLabelText("Name");
  await user.type(name, "!");
  await user.click(button("Save"));
  await waitFor(() => expect(name).toHaveAccessibleDescription(expect.stringContaining(taken)));
  expect(name).toHaveFocus();
  // AC6
  const long = "TC-1, TC-2 would have more than 100 steps. Nothing was saved.";
  handlers[`PATCH ${URL}/4`] = apiError(409, long, [{ field: "steps", message: long }], "conflict");
  await user.click(button("Save"));
  expect(await screen.findByText(long)).toBeVisible();
  expect(name).toHaveValue("Sign in as a customer!");
});

const stale = apiError(409, "Leo changed this shared step.", [], "stale_revision");

test("AC12: when two people edit it, nothing typed is lost and nothing is overwritten", async () => {
  const latest = { ...SIGN_IN, name: "Log in", steps: [step("Leo's")], revision: 2, case_count: 3 };
  const { handlers, calls } = fakeApi({ ...api(), [`PATCH ${URL}/4`]: stale });
  const { user, container } = openApp("/p/web/shared-steps/4/edit", MIA);
  await user.type((await screen.findAllByLabelText("Action"))[0] as HTMLElement, " now");
  handlers[`GET ${URL}/4`] = { body: latest };
  await user.click(button("Save"));
  const heading = await screen.findByRole("heading", { name: /Leo changed this shared step/ });
  await waitFor(() => expect(heading).toHaveFocus());
  expect(actions()[0]).toBe("Open the shop now");
  // She had not changed the name, so his stays.
  expect(screen.getByLabelText("Name")).toHaveValue("Log in");
  expect(screen.getByText("This changes 3 cases.")).toBeVisible();
  await expectAccessible(container);
  handlers[`PATCH ${URL}/4`] = { body: { ...latest, revision: 3, updated_cases: 3 } };
  await user.click(button("Replace with mine"));
  await screen.findByText(/3 test cases got a new version/);
  expect(sent(calls, "PATCH")[1]).toMatchObject({ revision: 2, name: "Log in" });
});

test("one that was archived meanwhile is restored from the editor", async () => {
  const archived = { ...SIGN_IN, is_archived: true, revision: 2 };
  const { handlers, calls } = fakeApi({ ...api(), [`PATCH ${URL}/4`]: apiError(409, "It is archived.") });
  const { user } = openApp("/p/web/shared-steps/4/edit", MIA);
  await user.type(await screen.findByLabelText("Name"), "!");
  handlers[`GET ${URL}/4`] = { body: archived };
  await user.click(button("Save"));
  await screen.findByRole("heading", { name: /Leo archived this shared step/ });
  handlers[`POST ${URL}/4/restore`] = { body: { ...SIGN_IN, revision: 3 } };
  await user.click(button("Restore"));
  await waitFor(() => expect(screen.queryByRole("heading", { name: /archived/ })).not.toBeInTheDocument());
  handlers[`PATCH ${URL}/4`] = { body: { ...SIGN_IN, revision: 4, updated_cases: 0 } };
  await user.click(button("Save"));
  await waitFor(() => expect(sent(calls, "PATCH")).toHaveLength(2));
  expect(sent(calls, "PATCH")[1]).toMatchObject({ revision: 3, name: "Sign in as a customer!" });
});

test("unsaved text is protected: leaving asks, and an expired session keeps it", async () => {
  fakeApi({ ...api(), "POST /api/v1/auth/login": { body: { access_token: "new", user: MIA } } });
  const { user, router } = openApp("/p/web/shared-steps/new", MIA);
  await user.type(await screen.findByLabelText("Name"), "Half");
  await user.click(screen.getByRole("link", { name: "Cancel" }));
  await user.click(within(await screen.findByRole("dialog", { name: "Leave without saving?" })).getAllByRole("button")[0] as HTMLElement);
  expect(router.state.location.pathname).toBe("/p/web/shared-steps/new");
  act(() => expireSession("token-of-Mia", false));
  await user.type(await screen.findByLabelText("Email"), MIA.email);
  await user.type(screen.getByLabelText("Password"), "secret");
  await user.click(button("Sign in"));
  expect(await screen.findByLabelText("Name")).toHaveValue("Half");
  expect(screen.getByText(/Your text is back/)).toBeVisible();
});

test("a viewer who opens the editor by its address is told why it is closed", async () => {
  fakeApi(api("viewer"));
  openApp("/p/web/shared-steps/4/edit", MIA);
  expect(await screen.findByText("You cannot edit shared steps in Web shop")).toBeVisible();
});

// In test cases

const openCase = async (more: Parameters<typeof fakeApi>[0] = {}) => {
  const fake = fakeApi({ ...api(), ...more });
  const app = openApp("/p/web/cases/TC-1/edit", MIA);
  await screen.findByLabelText("Title");
  return { ...fake, ...app };
};

test("AC2: a shared step goes between two steps with the keyboard alone", async () => {
  const saved = { ...CASE, steps: [CASE.steps[0], USE, CASE.steps[1]], version: 2, revision: 2 };
  const { user, calls, handlers, container } = await openCase({ [`PATCH ${CASES}/TC-1`]: { body: saved } });
  await press(user, "Insert shared step below step 1");
  const dialog = await screen.findByRole("dialog", { name: "Insert a shared step" });
  await within(dialog).findByText(SIGN_IN.name, { selector: "strong" });
  await expectAccessible(document.body);
  await press(user, `Insert ${SIGN_IN.name}`);
  await waitFor(() => expect(dialog).not.toBeInTheDocument());
  expect(legends()).toEqual(["Step 1", `Steps 2 to 4: ${SIGN_IN.name}`, "Step 5"]);
  const group = screen.getByRole("group", { name: /Steps 2 to 4/ });
  expect(group).toHaveFocus();
  expect(within(group).getAllByRole("heading").map((item) => item.textContent)).toEqual(["Step 2", "Step 3", "Step 4"]);
  expect(within(group).queryByRole("textbox")).not.toBeInTheDocument();
  const link = within(group).getByRole("link", { name: /Open Sign in/ });
  expect(link).toHaveAttribute("target", "_blank");
  expect(link).toHaveAttribute("rel", "opener");
  expect(screen.getByText("Sign in as a customer was added as steps 2 to 4.")).toBeInTheDocument();
  await expectAccessible(container);

  await press(user, "Move down steps 2 to 4");
  expect(legends()).toEqual(["Step 1", "Step 2", `Steps 3 to 5: ${SIGN_IN.name}`]);
  expect(button("Move up steps 3 to 5")).toHaveFocus();
  await user.keyboard("{Enter}");
  handlers[`GET ${CASES}/TC-1`] = { body: saved };
  await press(user, "Save");
  // The page of the case shows them the same way.
  const steps = await screen.findByRole("heading", { name: `Steps 2 to 4: ${SIGN_IN.name}` });
  expect(within(steps).getByRole("link")).toHaveAttribute("href", "/p/web/shared-steps/4");
  expect(screen.getByRole("heading", { name: "Step 5" })).toBeVisible();
  expect(sent(calls, "PATCH")).toMatchObject([
    { revision: 1, steps: [CASE.steps[0], { shared_step_id: 4 }, CASE.steps[1]] },
  ]);
  await expectAccessible(container);
});

test("the dialog: nothing there yet, no words match, errors, and never a save", async () => {
  const { user, handlers, calls } = await openCase({
    [LIST]: apiError(500, "Broken"),
    [`GET ${URL}?archived=false&limit=50&q=x`]: page([]),
  });
  await user.type(screen.getByLabelText("Title"), "!");
  await user.click(button("Insert shared step at the end"));
  await screen.findByText("This could not be loaded");
  handlers[LIST] = page([]);
  await press(user, "Try again");
  expect(await screen.findByRole("heading", { name: "No shared steps yet" })).toBeVisible();
  const link = screen.getByRole("link", { name: /New shared step/ });
  expect(link).toHaveAttribute("href", "/p/web/shared-steps/new");
  expect(link).toHaveAttribute("target", "_blank");
  await user.type(screen.getByLabelText("Search by name"), "x{Enter}");
  expect(await screen.findByText("No shared step has these words in its name.")).toBeVisible();
  await user.clear(screen.getByLabelText("Search by name"));

  // Made in the other tab. Then someone archives it before it is chosen.
  handlers[LIST] = page([SIGN_IN]);
  await press(user, "Cancel");
  expect(button("Insert shared step at the end")).toHaveFocus();
  await press(user, "Insert shared step at the end");
  await screen.findByRole("button", { name: `Insert ${SIGN_IN.name}` });
  handlers[`GET ${URL}/4`] = apiError(404, "Shared step not found.");
  await press(user, `Insert ${SIGN_IN.name}`);
  expect(await screen.findByText("Shared step not found.")).toBeVisible();
  expect(sent(calls, "PATCH")).toEqual([]);
  expect(screen.getByLabelText("Title")).toHaveValue("Pay!");
});

test("no more than 100 steps fit in a case", async () => {
  const many = Array.from({ length: 98 }, (_, number) => step(`Step ${number}`));
  const { user } = await openCase({ [`GET ${CASES}/TC-1`]: { body: { ...CASE, steps: many } } });
  await press(user, "Insert shared step at the end");
  const insert = await screen.findByRole("button", { name: `Insert ${SIGN_IN.name}` });
  expect(insert).toHaveAttribute("aria-disabled", "true");
  expect(screen.getByText(/There is only room for 2 more/)).toBeVisible();
  await user.click(insert);
  expect(insert).toBeInTheDocument();
  await user.click(button("Cancel"));
  await press(user, "Add step");
  await press(user, "Add step");
  expect(button("Add step")).toHaveAttribute("aria-disabled", "true");
  expect(screen.getByText(/This test case has 100 steps, and more are not possible/)).toBeVisible();
}, 20_000);

test("AC10: turned into normal steps, they can be edited in this case only", async () => {
  const { user, calls } = await openCase({
    [`GET ${CASES}/TC-1`]: { body: { ...CASE, steps: [step("First"), USE] } },
    [`PATCH ${CASES}/TC-1`]: { body: { ...CASE, revision: 2 } },
  });
  await press(user, "Turn into normal steps steps 2 to 4");
  expect(legends()).toEqual(["Step 1", "Step 2", "Step 3", "Step 4"]);
  expect(actions()).toEqual(["First", ...SIGN_IN.steps.map((item) => item.action)]);
  expect(screen.getAllByLabelText("Action")[1]).toHaveFocus();
  await user.keyboard("{End} now");
  await user.click(button("Save"));
  await waitFor(() => expect(sent(calls, "PATCH")).toHaveLength(1));
  expect(sent(calls, "PATCH")[0]).toMatchObject({
    steps: [step("First"), step("Open the shop now"), ...SIGN_IN.steps.slice(1)],
  });
});

test("AC9: an archived shared step is explained at its place in the case", async () => {
  const text = "Sign in as a customer is archived. Restore it before you add it to a test case.";
  const { user } = await openCase({
    [`GET ${CASES}/TC-1`]: { body: { ...CASE, steps: [step("First"), USE] } },
    [`PATCH ${CASES}/TC-1`]: apiError(409, text, [{ field: "steps.1.shared_step_id", message: text }], "conflict"),
  });
  await user.type(screen.getByLabelText("Title"), "!");
  await user.click(button("Save"));
  const group = screen.getByRole("group", { name: /Steps 2 to 4/ });
  await waitFor(() => expect(group).toHaveAccessibleDescription(text));
  expect(group).toHaveFocus();
  expect(screen.getAllByText(text)).toHaveLength(1);
  // It is not a conflict with somebody else's version of the case.
  expect(screen.queryByRole("heading", { name: /after you opened it/ })).not.toBeInTheDocument();
});

test("AC12: an open case editor hears of an edited shared step and shows its new text", async () => {
  const { user, handlers, calls } = await openCase({
    [`GET ${CASES}/TC-1`]: { body: { ...CASE, steps: [step("First"), USE] } },
    [`PATCH ${CASES}/TC-1`]: apiError(409, "Leo changed this test case.", [], "stale_revision"),
  });
  await user.type(screen.getByLabelText("Title"), "!");
  const now = { ...USE, steps: [step("Go to the shop")] };
  handlers[`GET ${CASES}/TC-1`] = {
    body: { ...CASE, steps: [step("First"), now], version: 2, revision: 2, updated_by: "Leo" },
  };
  await user.click(button("Save"));
  await screen.findByRole("heading", { name: /Leo changed this test case/ });
  expect(screen.getByText(/has new text\. Your steps show it already/)).toBeVisible();
  expect(legends()).toEqual(["Step 1", `Step 2: ${SIGN_IN.name}`]);
  expect(screen.getByText("Go to the shop")).toBeVisible();
  expect(screen.getByLabelText("Title")).toHaveValue("Pay!");
  await user.click(button("Replace with mine"));
  await waitFor(() => expect(sent(calls, "PATCH")).toHaveLength(2));
  expect(sent(calls, "PATCH")[1]).toMatchObject({
    revision: 2,
    title: "Pay!",
    steps: [step("First"), { shared_step_id: 4 }],
  });
});

test("AC4, AC5: an old version shows its own text under the name of today", async () => {
  const old = { version: 1, title: "Pay", preconditions: "", steps: [{ ...USE, name: "Log in" }], created_by: "Mia", created_at: CASE.created_at };
  fakeApi({ ...api(), [`GET ${CASES}/TC-1/versions/1`]: { body: old } });
  openApp("/p/web/cases/TC-1/versions/1", MIA);
  expect(await screen.findByRole("heading", { name: "Steps 1 to 3: Log in" })).toBeVisible();
  expect(screen.getByText("Select Sign in")).toBeVisible();
});

// Found in the review

test.each(["Cancel", "Escape"])("%s stops an insert that is still on its way", async (how) => {
  const slow = later(SIGN_IN);
  const { user } = await openCase({ [`GET ${URL}/4`]: slow.handler });
  await press(user, "Insert shared step below step 1");
  await screen.findByRole("button", { name: `Insert ${SIGN_IN.name}` });
  await press(user, `Insert ${SIGN_IN.name}`);
  if (how === "Escape") await user.keyboard("{Escape}");
  else await press(user, "Cancel");
  await user.type(screen.getAllByLabelText("Action")[0] as HTMLElement, " and more");
  await slow.arrive();
  expect(actions()).toEqual(["First and more", "Last"]);
  expect(legends()).toEqual(["Step 1", "Step 2"]);
  expect(screen.getAllByLabelText("Action")[0]).toHaveFocus();
});

test("an insert that takes long builds on the steps as they are by then", async () => {
  const slow = later(SIGN_IN);
  const { user } = await openCase({ [`GET ${URL}/4`]: slow.handler });
  await press(user, "Insert shared step below step 1");
  await screen.findByRole("button", { name: `Insert ${SIGN_IN.name}` });
  await press(user, `Insert ${SIGN_IN.name}`);
  const [first, last] = screen.getAllByLabelText("Action") as [HTMLElement, HTMLElement];
  fireEvent.change(first, { target: { value: "First again" } });
  fireEvent.change(last, { target: { value: "Last again" } });
  await slow.arrive();
  expect(legends()).toEqual(["Step 1", `Steps 2 to 4: ${SIGN_IN.name}`, "Step 5"]);
  expect(actions()).toEqual(["First again", "Last again"]);
});

test("the dialog does not insert a shared step that was archived while it was open", async () => {
  const { user, handlers } = await openCase();
  await press(user, "Insert shared step at the end");
  await screen.findByRole("button", { name: `Insert ${SIGN_IN.name}` });
  handlers[`GET ${URL}/4`] = { body: { ...SIGN_IN, is_archived: true, revision: 2 } };
  handlers[LIST] = page([]);
  await press(user, `Insert ${SIGN_IN.name}`);
  const dialog = screen.getByRole("dialog", { name: "Insert a shared step" });
  expect(await within(dialog).findByText(/Sign in as a customer is archived\. Restore it/)).toBeVisible();
  await waitFor(() => expect(screen.queryByRole("button", { name: /^Insert Sign/ })).not.toBeInTheDocument());
  await press(user, "Cancel");
  expect(legends()).toEqual(["Step 1", "Step 2"]);
});

test("a delete that takes long does not take someone away who left the page", async () => {
  const slow = later(null, 204);
  const unused = { ...SIGN_IN, case_count: 0, was_used: false };
  const { user, router } = await (async () => {
    fakeApi({
      ...api("qa_lead"),
      [`GET ${URL}/4`]: { body: unused },
      [USED]: page([]),
      [`DELETE ${URL}/4`]: slow.handler,
    });
    return openApp("/p/web/shared-steps/4", MIA);
  })();
  await user.click(await screen.findByRole("button", { name: "Delete" }));
  await press(user, "Delete shared step");
  await press(user, "Cancel");
  await act(() => router.navigate("/p/web/cases/TC-1/edit"));
  await user.type(await screen.findByLabelText("Title"), "!");
  await slow.arrive();
  expect(router.state.location.pathname).toBe("/p/web/cases/TC-1/edit");
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("deleting a case shows at once that its shared step is free", async () => {
  const one = { ...SIGN_IN, case_count: 1 };
  const { handlers } = fakeApi({
    ...api("qa_lead"),
    [`GET ${URL}/4`]: { body: one },
    [LIST]: page([one]),
    [USED]: page([using("TC-1")]),
    [`GET ${CASES}/TC-1`]: { body: { ...CASE, steps: [USE] } },
    [`GET ${CASES}/search?archived=false&limit=50`]: page([]),
    [`DELETE ${CASES}/TC-1`]: { status: 204 },
  });
  const { user, router } = openApp("/p/web/shared-steps", MIA);
  await user.click(await screen.findByRole("link", { name: SIGN_IN.name }));
  await user.click(await screen.findByRole("link", { name: "Title of TC-1" }));
  await user.click(await screen.findByRole("button", { name: "Delete" }));
  const free = { ...one, case_count: 0, was_used: false };
  const [slowOne, slowList] = [later(free), later(page([free]).body)];
  handlers[`GET ${URL}/4`] = slowOne.handler;
  handlers[LIST] = slowList.handler;
  handlers[USED] = page([]);
  await user.click(button("Delete test case"));
  await screen.findByText("TC-1 was deleted.");
  // Until the server answers they load, and never show the old number.
  await act(() => router.navigate("/p/web/shared-steps"));
  expect(await screen.findByText("Loading shared steps")).toBeVisible();
  expect(screen.queryByRole("cell")).not.toBeInTheDocument();
  await slowList.arrive();
  await act(() => router.navigate("/p/web/shared-steps/4"));
  expect(await screen.findByText("Loading the shared step")).toBeVisible();
  expect(screen.queryByText("1 case")).not.toBeInTheDocument();
  await slowOne.arrive();
  expect(await screen.findByRole("button", { name: "Delete" })).toBeVisible();
  expect(screen.getByText("0 cases")).toBeVisible();
  expect(await screen.findByText("Not used in any case yet")).toBeVisible();
  await act(() => router.navigate("/p/web/shared-steps"));
  await waitFor(() => expect(screen.getAllByRole("cell")[2]).toHaveTextContent("0"));
});

test("after an expired session, a conflict still names the shared steps that changed before", async () => {
  const stale = apiError(409, "Leo changed this test case.", [], "stale_revision");
  const { user, handlers } = await openCase({
    "POST /api/v1/auth/login": { body: { access_token: "new", user: MIA } },
    [`GET ${CASES}/TC-1`]: { body: { ...CASE, steps: [step("First"), USE] } },
    [`PATCH ${CASES}/TC-1`]: stale,
  });
  await user.type(screen.getByLabelText("Title"), "!");
  const now = { ...USE, steps: [step("Go to the shop")] };
  const latest = { ...CASE, steps: [step("First"), now], version: 2, revision: 2, updated_by: "Leo" };
  handlers[`GET ${CASES}/TC-1`] = { body: latest };
  await user.click(button("Save"));
  await screen.findByText(/has new text/);
  act(() => expireSession("token-of-Mia", false));
  await user.type(await screen.findByLabelText("Email"), MIA.email);
  await user.type(screen.getByLabelText("Password"), "secret{Enter}");
  expect(await screen.findByLabelText("Title")).toHaveValue("Pay!");
  await user.click(button("Save"));
  expect(await screen.findByText(/has new text\. Your steps show it already/)).toBeVisible();
});

test.each(["shared step", "case"])("once a %s is restored, nothing says that it is archived", async (what) => {
  const text = `This ${what} is archived. Restore it before you change it.`;
  const [url, item, path] =
    what === "case" ? [`${CASES}/TC-1`, CASE, "cases/TC-1"] : [`${URL}/4`, SIGN_IN, "shared-steps/4"];
  const { handlers } = fakeApi({ ...api(), [`PATCH ${url}`]: apiError(409, text, [], "conflict") });
  const { user } = openApp(`/p/web/${path}/edit`, MIA);
  await user.type(await screen.findByLabelText(what === "case" ? "Title" : "Name"), "!");
  handlers[`GET ${url}`] = { body: { ...item, is_archived: true, revision: 2 } };
  await user.click(button("Save"));
  await screen.findByRole("heading", { name: /archived this/ });
  handlers[`POST ${url}/restore`] = { body: { ...item, revision: 3 } };
  await user.click(button("Restore"));
  await waitFor(() => expect(screen.queryByRole("heading", { name: /archived this/ })).not.toBeInTheDocument());
  expect(screen.queryByText(text)).not.toBeInTheDocument();
});

test("a shared step that was deleted after its page was left does not come back", async () => {
  const slow = later(null, 204);
  const { handlers } = fakeApi({
    ...api("qa_lead"),
    [`GET ${URL}/4`]: { body: { ...SIGN_IN, case_count: 0, was_used: false } },
    [USED]: page([]),
    [`DELETE ${URL}/4`]: slow.handler,
  });
  const { user, router } = openApp("/p/web/shared-steps/4", MIA);
  await user.click(await screen.findByRole("button", { name: "Delete" }));
  await press(user, "Delete shared step");
  await press(user, "Cancel");
  await act(() => router.navigate("/p/web/cases/TC-1"));
  await slow.arrive();
  handlers[`GET ${URL}/4`] = apiError(404, "Shared step not found.");
  await act(() => router.navigate("/p/web/shared-steps/4"));
  expect(screen.queryByRole("button", { name: "Archive" })).not.toBeInTheDocument();
  expect(await screen.findByRole("heading", { name: "Shared step not found" })).toBeVisible();
});

test("a page that is open when its shared step is deleted says so once it loads again", async () => {
  const { handlers } = fakeApi(api());
  const { queryClient } = openApp("/p/web/shared-steps/4", MIA);
  await screen.findByRole("button", { name: "Archive" });
  handlers[`GET ${URL}/4`] = apiError(404, "Shared step not found.");
  await act(() => queryClient.invalidateQueries({ queryKey: ["project", 1, "shared-step"] }));
  expect(await screen.findByRole("heading", { name: "Shared step not found" })).toBeVisible();
  expect(screen.queryByRole("button", { name: "Archive" })).not.toBeInTheDocument();
});
