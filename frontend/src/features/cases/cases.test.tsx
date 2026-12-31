import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import type { UserEvent } from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { setNotice, setPageNotice } from "../../lib/notice";
import { expireSession, type User } from "../../lib/session";
import { ANA, apiError, expectAccessible, fakeApi, NOT_REVIEWED, openApp } from "../../test/app";

const MIA: User = { id: 3, email: "mia@example.com", name: "Mia", is_superadmin: false };
const LEO: User = { id: 2, email: "leo@example.com", name: "Leo", is_superadmin: false };
const project = (role: string) => ({
  body: [
    { id: 1, name: "Web shop", slug: "web", role },
    { id: 2, name: "Mobile app", slug: "app", role },
  ],
});
const step = (action: string, data = "", expected = "") => ({ action, data, expected });
const CASE = {
  key: "TC-1",
  title: "Pay with a saved card",
  preconditions: "One saved card.",
  steps: [step("Open the cart", "", "The total is shown"), step("Confirm")],
  priority: "high",
  kind: "manual",
  status: "active",
  tags: [] as string[],
  is_archived: false,
  version: 1,
  revision: 1,
  created_by: "Mia",
  created_at: "2026-12-29T10:00:00Z",
  updated_by: "Mia",
  updated_at: "2026-12-29T10:00:00Z",
  review: NOT_REVIEWED,
};
const history = (...versions: number[]) =>
  versions.map((version) => ({
    version,
    title: `Title ${version}`,
    created_by: version === 1 ? "Mia" : "claude (AI agent)",
    created_at: CASE.created_at,
  }));
const URL = "/api/v1/projects/1/test-cases";
const LIST = `GET ${URL}/search?archived=false&limit=50`;
const ARCHIVE = `GET ${URL}/search?archived=true&limit=50`;
const page = (items: unknown[], total = items.length, next_cursor: string | null = null) => ({
  body: { items, total, next_cursor },
});
const api = (role = "qa_engineer") => ({
  "GET /api/v1/projects": project(role),
  [LIST]: page([CASE]),
  [ARCHIVE]: page([]),
  "GET /api/v1/projects/1/tags": { body: [] },
  [`GET ${URL}/TC-1`]: { body: CASE },
  [`GET ${URL}/TC-1/versions`]: { body: history(1) },
});
const stale = apiError(409, "Leo changed this test case.", [], "stale_revision");
const button = (name: string | RegExp) => screen.getByRole("button", { name });
/** By keyboard: here all clicks are at the same place, so the next one would look like a double click. */
const press = async (user: UserEvent, name: string) => {
  act(() => button(name).focus());
  await user.keyboard("{Enter}");
};
const actions = () => screen.getAllByLabelText("Action").map((box) => (box as HTMLTextAreaElement).value);
const sent = (calls: { call: string; body: unknown }[], method: string) =>
  calls.filter(({ call }) => call.startsWith(method)).map(({ body }) => body);

// AC1

test("a project opens on its cases, and a new case leads to its own page", async () => {
  const made = { ...CASE, key: "TC-2", steps: [step("One"), step("Two", "42"), step("Three")] };
  const { calls } = fakeApi({
    ...api(),
    [`POST ${URL}`]: { status: 201, body: made },
    [`GET ${URL}/TC-2`]: { body: made },
    [`GET ${URL}/TC-2/versions`]: { body: history(1) },
  });
  const { user, router, container } = openApp("/p/web", MIA);
  await user.click(await screen.findByRole("link", { name: "New case" }));
  expect(router.state.location.pathname).toBe("/p/web/cases/new");
  await user.type(screen.getByLabelText("Title"), "Pay with a saved card");
  await user.type(screen.getByLabelText("Action"), "One");
  await press(user, "Add step");
  await user.keyboard("Two");
  await user.type(screen.getAllByLabelText(/Test data/)[1] as HTMLElement, "42");
  await press(user, "Add step");
  await user.keyboard("Three");
  await press(user, "Add step"); // Left empty, so it is not saved.
  await expectAccessible(container);
  await user.dblClick(button("Create test case"));

  expect(await screen.findByText("TC-2 was saved as version 1.")).toBeVisible();
  expect(await screen.findByRole("heading", { name: "TC-2 Pay with a saved card" })).toBeVisible();
  expect(router.state.location.pathname).toBe("/p/web/cases/TC-2");
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(sent(calls, "POST")).toEqual([
    {
      title: "Pay with a saved card",
      preconditions: "",
      steps: made.steps,
      priority: "medium",
      kind: "manual",
      status: "draft",
      tags: [],
    },
  ]);
  const steps = within(screen.getByRole("region", { name: "Steps" })).getAllByRole("listitem");
  expect(steps.map((item) => item.textContent)).toEqual([
    "Step 1ActionOne",
    "Step 2ActionTwoTest data42",
    "Step 3ActionThree",
  ]);
  await waitFor(() => expect(screen.getByRole("main")).toHaveFocus());
});

// AC2

test("a taken key is explained under the key field, and the text stays", async () => {
  const text = "This project already has a test case with the key SHOP-101.";
  const { calls } = fakeApi({
    ...api(),
    [`POST ${URL}`]: apiError(409, text, [{ field: "key", message: text }], "conflict"),
  });
  const { user } = openApp("/p/web/cases/new", MIA);
  await user.type(await screen.findByLabelText("Title"), "Pay");
  const key = screen.getByLabelText("Key (optional)");
  await user.type(key, "shop-101");
  await user.click(button("Create test case"));
  await waitFor(() => expect(key).toHaveAccessibleDescription(expect.stringContaining(text)));
  expect(key).toHaveFocus();
  expect(screen.getAllByText(text)).toHaveLength(1);
  expect(screen.getByLabelText("Title")).toHaveValue("Pay");
  expect(sent(calls, "POST")).toMatchObject([{ key: "shop-101", steps: [] }]);
});

// AC3

test("steps are added, inserted, moved and removed with the keyboard alone", async () => {
  fakeApi({ ...api(), [`GET ${URL}/TC-1`]: { body: { ...CASE, steps: [step("A"), step("B")] } } });
  const { user, container } = openApp("/p/web/cases/TC-1/edit", MIA);
  await screen.findByLabelText("Title");
  const numbers = () => screen.getAllByRole("group").map((group) => group.querySelector("legend")?.textContent);
  const box = (index: number) => screen.getAllByLabelText("Action")[index];

  await press(user, "Add step");
  expect(box(2)).toHaveFocus();
  await user.keyboard("C");
  await press(user, "Insert below step 1");
  expect(box(1)).toHaveFocus();
  await user.keyboard("New");
  expect(actions()).toEqual(["A", "New", "B", "C"]);

  await press(user, "Move down step 2");
  expect(actions()).toEqual(["A", "B", "New", "C"]);
  expect(button("Move down step 3")).toHaveFocus();
  await user.keyboard("{Enter}");
  expect(actions()).toEqual(["A", "B", "C", "New"]);
  // It cannot go further down, so the focus is on the way back.
  expect(button("Move down step 4")).toHaveAttribute("aria-disabled", "true");
  await press(user, "Move down step 4");
  expect(actions()).toEqual(["A", "B", "C", "New"]);
  act(() => button("Move up step 4").focus());
  expect(button("Move up step 4")).toHaveFocus();
  await user.keyboard("{Enter}{Enter}{Enter}");
  expect(actions()).toEqual(["New", "A", "B", "C"]);
  expect(button("Move down step 1")).toHaveFocus();
  expect(screen.getByText("Step 2 is now step 1.")).toHaveAttribute("role", "status");

  await press(user, "Remove step 2");
  expect(actions()).toEqual(["New", "B", "C"]);
  expect(box(1)).toHaveFocus();
  await press(user, "Remove step 3");
  expect(box(1)).toHaveFocus();
  expect(numbers()).toEqual(["Step 1", "Step 2"]);
  await expectAccessible(container);
  await press(user, "Remove step 2");
  await press(user, "Remove step 1");
  expect(button("Add step")).toHaveFocus();
  expect(screen.queryByLabelText("Action")).not.toBeInTheDocument();
});

/** The steps of the editor, and a double click at one place, whatever is under the pointer by then. */
async function openSteps(...names: string[]) {
  // A lead, for the Delete button.
  const steps = names.map((name) => step(name));
  const { calls } = fakeApi({
    ...api("qa_lead"),
    [`GET ${URL}/TC-1`]: { body: { ...CASE, steps } },
    [`PATCH ${URL}/TC-1`]: { body: { ...CASE, version: 2, revision: 2 } },
  });
  const { user, router } = openApp("/p/web/cases/TC-1/edit", MIA);
  await screen.findByLabelText("Title");
  const click = (name: string, detail: number, clientX = 10) => {
    const target = screen.queryByRole("button", { name }) ?? screen.getByRole("link", { name });
    act(() => target.focus()); // As the press of the mouse button does.
    fireEvent.click(target, { detail, clientX, clientY: 10 });
  };
  return { user, router, calls, click };
}

// Browsers differ in whether the second click counts as 2 on another button.
test.each([1, 2])("a double click moves a step once (second click counts as %i)", async (detail) => {
  const { user, click } = await openSteps("A", "B", "C");
  click("Move down step 1", 1);
  click("Move up step 2", detail); // Not where the pointer is, but the worst that could be there.
  expect(actions()).toEqual(["B", "A", "C"]);
  expect(button("Move down step 2")).toHaveFocus();
  await user.keyboard("{Enter}");
  expect(actions()).toEqual(["B", "C", "A"]);
});

test.each([1, 2])("a double click adds or removes one step (second click counts as %i)", async (detail) => {
  const { click } = await openSteps("A", "B", "C");
  click("Insert below step 1", 1);
  click("Insert below step 1", detail);
  expect(actions()).toEqual(["A", "", "B", "C"]);
  expect(screen.getAllByLabelText("Action")[1]).toHaveFocus();
  click("Add step", 1, 200);
  click("Add step", detail, 200);
  expect(actions()).toEqual(["A", "", "B", "C", ""]);
  click("Remove step 2", 1, 400);
  click("Remove step 2", detail, 400);
  expect(actions()).toEqual(["A", "B", "C", ""]);
});

test.each([1, 2])("a second click on a button that is off keeps the focus on the step (counts as %i)", async (detail) => {
  const { click } = await openSteps("A", "B");
  click("Move up step 2", 1);
  // On a phone the steps differ in height, and this one arrives under the finger.
  click("Move up step 1", detail);
  expect(actions()).toEqual(["B", "A"]);
  expect(button("Move down step 1")).toHaveFocus();
  // A click on it alone changes nothing, so it does not hold back the next click.
  click("Move up step 1", 1, 300);
  click("Move down step 1", 1, 300);
  expect(actions()).toEqual(["A", "B"]);
});

test("a key press right after a click at the same place counts", async () => {
  const { click } = await openSteps("A", "B", "C");
  click("Move down step 1", 1);
  click("Move down step 2", 0);
  expect(actions()).toEqual(["B", "C", "A"]);
});

test("the guard against double clicks ends with the editor", async () => {
  const { click, router } = await openSteps("A");
  click("Add step", 1); // Still empty, so leaving does not ask.
  await act(() => router.navigate("/p/web/cases/TC-1"));
  await screen.findByRole("button", { name: "Delete" });
  click("Delete", 1);
  expect(screen.getByRole("dialog", { name: "Delete TC-1?" })).toBeVisible();
});

// Adding a step scrolls the page, which can bring these under the pointer.
test.each([1, 2])("a double click on Add step never saves or leaves (second counts as %i)", async (detail) => {
  const { router, calls, click } = await openSteps("A");
  for (const under of ["Save", "Cancel"]) {
    click("Add step", 1);
    click(under, detail);
    expect(screen.getAllByLabelText("Action").at(-1)).toHaveFocus();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await act(() => new Promise((resolve) => setTimeout(resolve, 550)));
  }
  expect(sent(calls, "PATCH")).toEqual([]);
  expect(router.state.location.pathname).toBe("/p/web/cases/TC-1/edit");
  // A click of its own still counts, also at the same place.
  click("Save", 1);
  await waitFor(() => expect(router.state.location.pathname).toBe("/p/web/cases/TC-1"));
  expect(sent(calls, "PATCH")).toHaveLength(1);
});

test("a slow double click counts once too, where the system allows a slower one", async () => {
  const { click } = await openSteps("A", "B");
  click("Move down step 1", 1);
  await new Promise((resolve) => setTimeout(resolve, 550));
  click("Move down step 1", 2);
  expect(actions()).toEqual(["B", "A"]);
});

test("quick moves by keyboard, and clicks at different places, all count", async () => {
  const { user, click } = await openSteps("A", "B", "C", "D");
  act(() => button("Move down step 1").focus());
  await user.keyboard("{Enter}{Enter}");
  expect(actions()).toEqual(["B", "C", "A", "D"]);
  click("Move up step 3", 1, 10);
  click("Move up step 2", 1, 90);
  expect(actions()).toEqual(["A", "B", "C", "D"]);
});

test("a hundred steps are the most", async () => {
  const steps = Array.from({ length: 99 }, (_, index) => step(`Step ${index}`));
  fakeApi({ ...api(), [`GET ${URL}/TC-1`]: { body: { ...CASE, steps } } });
  openApp("/p/web/cases/TC-1/edit", MIA);
  await screen.findByLabelText("Title");
  fireEvent.click(button("Add step"));
  expect(actions()).toHaveLength(100);
  for (const name of ["Add step", "Insert below step 1"]) {
    expect(button(name)).toHaveAttribute("aria-disabled", "true");
    fireEvent.click(button(name));
  }
  expect(actions()).toHaveLength(100);
  expect(screen.getByText(/more are not possible/)).toBeVisible();
});

test("the first choice in a list counts, also after a refused save", async () => {
  const { calls } = fakeApi({ ...api(), [`POST ${URL}`]: apiError(500, "Something broke.") });
  const { user } = openApp("/p/web/cases/new", MIA);
  await user.type(await screen.findByLabelText("Title"), "Pay");
  for (const [priority, kind, status] of [
    ["Critical", "Automated", "Active"],
    ["Low", "Manual", "Draft"],
  ] as const) {
    await user.selectOptions(screen.getByLabelText("Priority"), priority);
    await user.selectOptions(screen.getByLabelText("Kind"), kind);
    await user.selectOptions(screen.getByLabelText("Status"), status);
    await user.click(button("Create test case"));
    await screen.findByText("Something broke.");
  }
  expect(sent(calls, "POST")).toMatchObject([
    { priority: "critical", kind: "automated", status: "active" },
    { priority: "low", kind: "manual", status: "draft" },
  ]);
});

// AC4

test("mistakes are shown at their fields, and nothing is sent", async () => {
  const { calls } = fakeApi(api());
  const { user, container } = openApp("/p/web/cases/new", MIA);
  const title = await screen.findByLabelText("Title");
  await user.type(screen.getByLabelText("Key (optional)"), "TC1");
  await user.type(screen.getByLabelText(/Test data/), "4242");
  await user.click(button("Create test case"));
  expect(title).toHaveFocus();
  expect(title).toHaveAccessibleDescription("Fill in this field.");
  expect(screen.getByLabelText("Key (optional)")).toHaveAccessibleDescription(/such as TC-1 or SHOP-T101/);
  expect(screen.getByLabelText("Action")).toHaveAccessibleDescription("Fill in this field.");
  await expectAccessible(container);

  await user.type(title, "Pay");
  await user.clear(screen.getByLabelText("Key (optional)"));
  await user.click(button("Create test case"));
  expect(screen.getByLabelText("Action")).toHaveFocus();
  // The message goes with its step, and an empty step needs no action.
  await press(user, "Insert below step 1");
  await press(user, "Move up step 2");
  const [first, second] = screen.getAllByLabelText("Action");
  expect(first).not.toHaveAccessibleDescription();
  expect(second).toHaveAccessibleDescription("Fill in this field.");
  fireEvent.change(title, { target: { value: "x".repeat(201) } });
  await user.click(button("Create test case"));
  expect(title).toHaveAccessibleDescription("Use at most 200 characters. This has 201.");
  expect(sent(calls, "POST")).toEqual([]);
});

test("what the server says about a step lands on that step, past the empty ones", async () => {
  const text = "This contains a character that cannot be stored.";
  fakeApi({
    ...api(),
    [`PATCH ${URL}/TC-1`]: apiError(422, "Check it.", [{ field: "steps.1.expected", message: text }]),
  });
  const { user } = openApp("/p/web/cases/TC-1/edit", MIA);
  await screen.findByLabelText("Title");
  await press(user, "Insert below step 1");
  await user.click(button("Save"));
  const third = screen.getAllByLabelText(/Expected result/)[2];
  await waitFor(() => expect(third).toHaveAccessibleDescription(text));
  expect(third).toHaveFocus();
  expect(screen.getAllByText(text)).toHaveLength(1);
});

// AC7

test("the history leads to an old version, which says that it is old", async () => {
  fakeApi({
    ...api("viewer"),
    [`GET ${URL}/TC-1`]: { body: { ...CASE, version: 2 } },
    [`GET ${URL}/TC-1/versions`]: { body: history(2, 1) },
    [`GET ${URL}/TC-1/versions/1`]: {
      body: { ...history(1)[0], preconditions: "", steps: [step("Old step")] },
    },
  });
  const { user, container, router } = openApp("/p/web/cases/tc-1", MIA);
  const table = await screen.findByRole("table");
  const rows = within(table).getAllByRole("row").slice(1);
  expect(rows.map((row) => row.textContent)).toEqual([
    expect.stringMatching(/^Version 2 \(current\)Title 2claude \(AI agent\).*2026/),
    expect.stringMatching(/^Version 1Title 1Mia.*2026/),
  ]);
  await expectAccessible(container);
  await user.click(within(table).getByRole("link", { name: "Version 1" }));
  expect(await screen.findByText("Old step")).toBeVisible();
  expect(screen.getByText(/This is not the current version. TC-1 is now at version 2/)).toBeVisible();
  expect(screen.getByText("No preconditions")).toBeVisible();
  expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  await expectAccessible(container);
  await user.click(screen.getByRole("link", { name: "Open the current version" }));
  expect(router.state.location.pathname).toBe("/p/web/cases/TC-1");
});

test("an unknown case or version says so and leads on", async () => {
  fakeApi({
    ...api(),
    [`GET ${URL}/TC-9`]: apiError(404, "Test case not found."),
    [`GET ${URL}/TC-1/versions/7`]: apiError(404, "This test case has no such version."),
  });
  const { router } = openApp("/p/web/cases/TC-9", MIA);
  expect(await screen.findByRole("heading", { name: "Test case not found" })).toBeVisible();
  expect(screen.getByRole("link", { name: "All test cases" })).toHaveAttribute("href", "/p/web/cases");
  await act(() => router.navigate("/p/web/cases/TC-1/versions/7"));
  expect(await screen.findByRole("heading", { name: "Version not found" })).toBeVisible();
  await act(() => router.navigate("/p/web/cases/TC-9/edit"));
  expect(await screen.findByRole("heading", { name: "Test case not found" })).toBeVisible();
});

// AC8

async function openConflict(theirs: object = {}) {
  const latest = { ...CASE, title: "Leo's title", version: 2, revision: 2, updated_by: "Leo", ...theirs };
  const fake = fakeApi({ ...api(), [`PATCH ${URL}/TC-1`]: stale });
  const app = openApp("/p/web/cases/TC-1/edit", MIA);
  const title = await screen.findByLabelText("Title");
  await app.user.clear(title);
  await app.user.type(title, "Mia's title");
  await app.user.selectOptions(screen.getByLabelText("Priority"), "Low");
  fake.handlers[`GET ${URL}/TC-1`] = { body: latest };
  await app.user.click(button("Save"));
  return { ...fake, ...app, title, latest };
}

test("two people editing: nothing is overwritten and nothing typed is lost", async () => {
  const { user, calls, handlers, title, latest, container, router } = await openConflict();
  const heading = await screen.findByRole("heading", { name: /Leo changed this test case/ });
  await waitFor(() => expect(heading).toHaveFocus());
  expect(title).toHaveValue("Mia's title");
  expect(screen.getByLabelText("Priority")).toHaveValue("low");
  const link = screen.getByRole("link", { name: "Open the latest version in a new tab" });
  expect(link).toHaveAttribute("href", "/p/web/cases/TC-1");
  expect(link).toHaveAttribute("target", "_blank");
  // Browsers copy the sign-in to a new tab only with an opener.
  expect(link).toHaveAttribute("rel", "opener");
  await expectAccessible(container);

  // Saving again without a decision is refused again.
  await user.click(button("Save"));
  await screen.findByRole("heading", { name: /Leo changed this test case/ });
  expect(sent(calls, "PATCH")).toMatchObject([{ revision: 1 }, { revision: 1 }]);

  const mine = { ...latest, title: "Mia's title", version: 3, revision: 3 };
  handlers[`PATCH ${URL}/TC-1`] = { body: mine };
  handlers[`GET ${URL}/TC-1`] = { body: mine };
  await user.click(button("Replace with mine"));
  expect(await screen.findByRole("heading", { name: "TC-1 Mia's title" })).toBeVisible();
  expect(router.state.location.pathname).toBe("/p/web/cases/TC-1");
  expect(sent(calls, "PATCH")[2]).toMatchObject({ revision: 2, title: "Mia's title", priority: "low" });
});

test("replacing never covers a change that was not shown", async () => {
  const { user, calls, handlers, latest } = await openConflict();
  await screen.findByRole("heading", { name: /Leo changed/ });
  handlers[`GET ${URL}/TC-1`] = { body: { ...latest, revision: 3, updated_by: "Ana" } };
  await user.click(button("Replace with mine"));
  expect(await screen.findByRole("heading", { name: /Ana changed this test case/ })).toBeVisible();
  expect(sent(calls, "PATCH")).toMatchObject([{ revision: 1 }, { revision: 2 }]);
});

/** Mia changes the title and `mine`, while someone else saves `theirs`. */
async function meet(mine: [label: string, option: string][], theirs: object, by = "Leo") {
  const latest = { ...CASE, ...theirs, revision: 2, updated_by: by };
  const fake = fakeApi({ ...api(), ...logins, [`PATCH ${URL}/TC-1`]: stale });
  const app = openApp("/p/web/cases/TC-1/edit", MIA);
  await app.user.type(await screen.findByLabelText("Title"), "!");
  for (const [label, option] of mine) await app.user.selectOptions(screen.getByLabelText(label), option);
  fake.handlers[`GET ${URL}/TC-1`] = { body: latest };
  await app.user.click(button("Save"));
  const panel = async (name: string) =>
    (await screen.findByRole("region", { name: new RegExp(`${name} changed this test case`) })).textContent;
  return { ...fake, ...app, latest, panel };
}
const MINE = "Pay with a saved card!";

test("a detail that only the other one changed is kept, and the form shows it", async () => {
  const theirs = { priority: "critical", kind: "automated", status: "draft", title: "Leo's" };
  const { user, calls, panel, container } = await meet([], theirs);
  const text = await panel("Leo");
  expect(text).toMatch(/priority was set to Critical\. You had not changed it, so it stays that way/);
  expect(text).toMatch(/kind was set to Automated.*status was set to Draft/);
  expect(text).not.toMatch(/yours is/);
  expect(text).toMatch(/your title, preconditions and steps are saved on top, and the latest ones stay in the version history/);
  expect(screen.getByLabelText("Priority")).toHaveValue("critical");
  await expectAccessible(container);
  await user.click(button("Replace with mine"));
  await waitFor(() => expect(sent(calls, "PATCH")).toHaveLength(2));
  expect(sent(calls, "PATCH")[1]).toEqual({
    revision: 2,
    title: MINE,
    tags: [],
    preconditions: CASE.preconditions,
    steps: CASE.steps,
    priority: "critical",
    kind: "automated",
    status: "draft",
  });
});

test.each([
  ["Priority", "Low", { priority: "critical" }, /priority was set to Critical, and yours is Low/, { priority: "low" }],
  ["Kind", "Automated", { kind: "manual" }, null, { kind: "automated" }],
  ["Status", "Draft", { status: "draft" }, null, { status: "draft" }],
] as const)("%s: hers wins, and the panel says so if both changed it", async (label, option, theirs, says, result) => {
  const { user, calls, panel } = await meet([[label, option]], theirs);
  const text = await panel("Leo");
  if (says) expect(text).toMatch(says);
  else expect(text).not.toMatch(/was set to/);
  await user.click(button("Replace with mine"));
  await waitFor(() => expect(sent(calls, "PATCH")).toHaveLength(2));
  expect(sent(calls, "PATCH")[1]).toMatchObject({ revision: 2, ...result });
});

test("changed yet again: she is asked again, and her own choices still count as hers", async () => {
  const { user, calls, handlers, latest, panel } = await meet([["Kind", "Automated"]], {
    priority: "critical",
    kind: "automated",
  });
  expect(await panel("Leo")).not.toMatch(/kind/);
  handlers[`GET ${URL}/TC-1`] = {
    body: { ...latest, priority: "low", kind: "manual", revision: 3, updated_by: "Ana" },
  };
  await user.click(button("Replace with mine"));
  const text = await panel("Ana");
  expect(text).toMatch(/priority was set to Low\. You had not changed it/);
  // Ana changed it after Mia last looked, so Mia hears that hers replaces it.
  expect(text).toMatch(/kind was set to Manual, and yours is Automated/);
  // She may still decide otherwise, and sees at once what that means.
  await user.selectOptions(screen.getByLabelText("Priority"), "Medium");
  await user.click(button("Replace with mine"));
  await waitFor(() => expect(sent(calls, "PATCH")).toHaveLength(3));
  expect(sent(calls, "PATCH")[2]).toMatchObject({ revision: 3, priority: "medium", kind: "automated" });
});

test("text restored after an expired session is compared with what she started from", async () => {
  const { user, calls, handlers, latest, panel } = await meet([["Status", "Draft"]], { priority: "critical" });
  await panel("Leo");
  await user.click(button("Replace with mine")); // Refused again. Now the session ends.
  await panel("Leo");
  act(() => expireSession("token-of-Mia", false));
  handlers[`GET ${URL}/TC-1`] = {
    body: { ...latest, priority: "low", kind: "automated", revision: 3, updated_by: "Ana" },
  };
  await signIn(user, MIA);
  expect(await screen.findByLabelText("Title")).toHaveValue(MINE);
  await user.click(button("Save"));
  const text = await panel("Ana");
  expect(text).toMatch(/priority was set to Low\. You had not changed it.*kind was set to Automated\. You had not/);
  expect(text).not.toMatch(/yours is/);
  await user.click(button("Replace with mine"));
  await waitFor(() => expect(sent(calls, "PATCH")).toHaveLength(4));
  expect(sent(calls, "PATCH")[3]).toMatchObject({
    revision: 3,
    title: MINE,
    priority: "low",
    kind: "automated",
    status: "draft",
  });
});

test.each(["Save", "Replace with mine"])("a detail stays hers when she picks the old value again, then %s", async (name) => {
  const { user, calls, handlers, latest, panel } = await meet([["Priority", "Low"]], { priority: "critical" });
  await panel("Leo");
  await user.selectOptions(screen.getByLabelText("Priority"), "High"); // What she started from.
  handlers[`GET ${URL}/TC-1`] = { body: { ...latest, revision: 3, updated_by: "Ana" } };
  await user.click(button(name));
  expect(await panel("Ana")).toMatch(/priority was set to Critical, and yours is High/);
  expect(screen.getByLabelText("Priority")).toHaveValue("high");
  await user.click(button("Replace with mine"));
  await waitFor(() => expect(sent(calls, "PATCH")).toHaveLength(3));
  expect(sent(calls, "PATCH")[2]).toMatchObject({ revision: 3, priority: "high" });
});

test("a detail she picks while the panel is open is hers, also after an expired session", async () => {
  const { user, handlers, latest, panel } = await meet([], { priority: "critical" });
  await panel("Leo");
  await user.selectOptions(screen.getByLabelText("Priority"), "Low");
  await user.selectOptions(screen.getByLabelText("Priority"), "Critical"); // The latest, by choice.
  expect(await panel("Leo")).not.toMatch(/priority was/);
  act(() => expireSession("token-of-Mia", false));
  handlers[`GET ${URL}/TC-1`] = { body: { ...latest, priority: "medium", revision: 3, updated_by: "Ana" } };
  await signIn(user, MIA);
  await user.click(await screen.findByRole("button", { name: "Save" }));
  expect(await panel("Ana")).toMatch(/priority was set to Medium, and yours is Critical/);
  expect(screen.getByLabelText("Priority")).toHaveValue("critical");
});

test("details that followed the server stay listed after another refusal", async () => {
  const { user, calls, panel } = await meet([], { priority: "critical" });
  for (const name of ["Save", "Replace with mine"]) {
    const before = sent(calls, "PATCH").length;
    await user.click(button(name));
    await waitFor(() => expect(sent(calls, "PATCH")).toHaveLength(before + 1));
    expect(await panel("Leo")).toMatch(/priority was set to Critical\. You had not changed it/);
  }
});

test("a detail set back to what she started from is listed if hers replaces it", async () => {
  const { user, handlers, latest, panel } = await meet([["Priority", "Low"]], { priority: "critical" });
  await panel("Leo");
  handlers[`GET ${URL}/TC-1`] = { body: { ...latest, priority: "high", revision: 3, updated_by: "Ana" } };
  await user.click(button("Replace with mine"));
  expect(await panel("Ana")).toMatch(/priority was set to High, and yours is Low/);
});

test("restoring never closes the panel for another case with the same key", async () => {
  const { user, calls, handlers } = await meet([], { is_archived: true });
  await screen.findByRole("heading", { name: /Leo archived this test case/ });
  // Deleted at revision 2, so the new one starts at 3: just what a restore would give.
  const other = { ...CASE, title: "Other", revision: 3, created_by: "Leo", created_at: "2026-12-29T11:00:00Z" };
  handlers[`POST ${URL}/TC-1/restore`] = { body: other };
  await user.click(button("Restore"));
  expect(
    await screen.findByRole("heading", { name: /TC-1 was deleted .* is now another test case by Leo/ }),
  ).toBeVisible();
  expect(button("Replace with mine")).toBeVisible();
  await user.click(button("Save"));
  await waitFor(() => expect(sent(calls, "PATCH")).toHaveLength(2));
  expect(sent(calls, "PATCH")[1]).toMatchObject({ revision: 1 });
});

test("restoring an archived case keeps the details that were changed before", async () => {
  const { user, calls, handlers } = await meet([], { priority: "critical", is_archived: true });
  await screen.findByRole("heading", { name: /Leo archived/ });
  const restored = { ...CASE, priority: "critical", kind: "automated", revision: 5, updated_by: "Mia" };
  handlers[`POST ${URL}/TC-1/restore`] = { body: restored };
  await user.click(button("Restore"));
  await user.click(await screen.findByRole("button", { name: "Replace with mine" }));
  await waitFor(() => expect(sent(calls, "PATCH")).toHaveLength(2));
  expect(sent(calls, "PATCH")[1]).toMatchObject({ revision: 5, priority: "critical", kind: "automated" });
});

test.each([
  ["a new version", { version: 2, revision: 2 }, "TC-1 was saved as version 2."],
  ["only details", { revision: 2 }, "The details of TC-1 were saved, without a new version."],
  ["nothing", {}, "Nothing was changed in TC-1."],
])("saving %s says so, at the top of the page", async (_, change, message) => {
  const scrollTo = vi.spyOn(window, "scrollTo");
  const focus = vi.spyOn(HTMLElement.prototype, "focus");
  fakeApi({ ...api(), [`PATCH ${URL}/TC-1`]: { body: { ...CASE, ...change } } });
  const { user } = openApp("/p/web/cases/TC-1/edit", MIA);
  await screen.findByLabelText("Title");
  // Only once the page of the case is there, or the old scroll position wins.
  scrollTo.mockImplementation(() => {
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/^TC-1 Pay/);
  });
  await user.click(button("Save"));
  const notice = await screen.findByText(message);
  expect(notice.closest("[role=status]")).toBeVisible();
  expect(scrollTo.mock.calls).toEqual([[0, 0]]);
  expect(scrollTo.mock.results).toMatchObject([{ type: "return" }]);
  expect(screen.getByRole("main")).toHaveFocus();
  expect(focus.mock.lastCall).toEqual([{ preventScroll: true }]);
  focus.mockRestore();
  scrollTo.mockRestore();
});

async function saveCase(more: object = {}) {
  const other = { body: { ...CASE, key: "TC-2", title: "Other" } };
  const fake = fakeApi({
    ...api("qa_lead"),
    [`PATCH ${URL}/TC-1`]: { body: { ...CASE, revision: 2 } },
    [`GET ${URL}/TC-2`]: other,
    [`GET ${URL}/TC-2/versions`]: { body: history(1) },
    [`GET ${URL}/TC-1/versions/1`]: { body: { ...history(1)[0], preconditions: "", steps: [] } },
    "GET /api/v1/projects/2/test-cases/search?archived=false&limit=50": page([]),
    ...more,
  });
  const app = openApp("/p/web/cases", MIA);
  await app.user.click(await screen.findByRole("link", { name: CASE.title }));
  await app.user.click(await screen.findByRole("link", { name: "Edit" }));
  await screen.findByLabelText("Title");
  await app.user.click(button("Save"));
  return { ...fake, ...app, message: await screen.findByText(/^The details of TC-1 were saved/) };
}

test("the message after a save stays while the page is read, and can be dismissed", async () => {
  const { message, user, router, queryClient } = await saveCase();
  await act(() => router.navigate("#main")); // "Skip to content".
  await act(() => queryClient.invalidateQueries());
  await act(() => new Promise((resolve) => setTimeout(resolve, 300)));
  expect(message).toBeVisible();
  await user.click(button("Dismiss"));
  expect(message).not.toBeInTheDocument();
});

test.each([
  ["the list", "/p/web/cases"],
  ["another case", "/p/web/cases/TC-2"],
  ["an old version", "/p/web/cases/TC-1/versions/1"],
  ["the editor", "/p/web/cases/TC-1/edit"],
  ["another project", "/p/app/cases"],
  ["Back", -1],
] as const)("the message after a save is gone on %s, and does not return", async (_, to) => {
  const { message, router } = await saveCase();
  await act(() => router.navigate(to as string));
  expect(message).not.toBeInTheDocument();
  await act(() => router.navigate("/p/web/cases/TC-1"));
  await screen.findByRole("heading", { name: /^TC-1/ });
  expect(screen.queryByText(/were saved/)).not.toBeInTheDocument();
});

test("other messages survive a change of page, as before", async () => {
  const { router } = await saveCase();
  act(() => setNotice("You left Mobile app."));
  for (const to of ["/p/web/cases", "/p/web/cases/TC-2", "/projects"]) {
    await act(() => router.navigate(to));
    expect(screen.getByText("You left Mobile app.")).toBeVisible();
  }
});

test("the message after a save goes with archiving, restoring and deleting", async () => {
  const { message, user, handlers } = await saveCase({
    [`POST ${URL}/TC-1/archive`]: apiError(500, "Something broke."),
    [`DELETE ${URL}/TC-1`]: { status: 204 },
  });
  await user.click(button("Archive"));
  await screen.findByText("Something broke.");
  expect(message).toBeVisible(); // Nothing happened, so it is still right.
  const archived = { body: { ...CASE, is_archived: true, revision: 3 } };
  handlers[`POST ${URL}/TC-1/archive`] = archived;
  handlers[`GET ${URL}/TC-1`] = archived;
  await user.click(button("Archive"));
  await screen.findByText(/This test case is archived/);
  expect(message).not.toBeInTheDocument();

  act(() => setPageNotice("About this page"));
  const restored = { body: { ...CASE, revision: 4 } };
  handlers[`POST ${URL}/TC-1/restore`] = restored;
  handlers[`GET ${URL}/TC-1`] = restored;
  await user.click(button("Restore"));
  await screen.findByRole("button", { name: "Archive" });
  expect(screen.queryByText("About this page")).not.toBeInTheDocument();

  act(() => setPageNotice("About this page"));
  await user.click(button("Delete"));
  await user.click(button("Delete test case"));
  expect(await screen.findByText("TC-1 was deleted.")).toBeVisible();
  expect(screen.queryByText("About this page")).not.toBeInTheDocument();
});

test("a case opened from the list starts at its top, and Back is left to the browser", async () => {
  const scrollTo = vi.spyOn(window, "scrollTo");
  fakeApi(api());
  const { user, router } = openApp("/p/web/cases", MIA);
  const link = await screen.findByRole("link", { name: CASE.title });
  expect(scrollTo).not.toHaveBeenCalled(); // A reload is the browser's as well.
  for (const calls of [1, 2]) {
    await user.click(calls === 1 ? link : screen.getByRole("link", { name: CASE.title }));
    await screen.findByRole("heading", { name: /^TC-1/ });
    expect(scrollTo).toHaveBeenCalledTimes(calls);
    expect(scrollTo).toHaveBeenLastCalledWith(0, 0);
    await act(() => router.navigate(-1));
    await screen.findByRole("heading", { name: "Test cases" });
    expect(scrollTo).toHaveBeenCalledTimes(calls);
  }
});

test("a case archived meanwhile can be restored, and the text is still there", async () => {
  const { user, calls, handlers, title } = await openConflict({ is_archived: true });
  await screen.findByRole("heading", { name: /Leo archived this test case/ });
  const restored = { ...CASE, revision: 3 };
  handlers[`POST ${URL}/TC-1/restore`] = { body: restored };
  await user.click(button("Restore"));
  await waitFor(() => expect(screen.queryByRole("heading", { name: /archived/ })).not.toBeInTheDocument());
  expect(title).toHaveValue("Mia's title");
  await user.click(button("Save"));
  await waitFor(() => expect(sent(calls, "PATCH")).toHaveLength(2));
  expect(sent(calls, "PATCH")[1]).toMatchObject({ revision: 3 });
});

test("content that changed before the archiving still needs a decision", async () => {
  const { user, handlers } = await openConflict({ is_archived: true, revision: 3 });
  await screen.findByRole("heading", { name: /Leo archived this test case/ });
  handlers[`POST ${URL}/TC-1/restore`] = { body: { ...CASE, revision: 4, updated_by: "Mia" } };
  await user.click(button("Restore"));
  expect(await screen.findByRole("heading", { name: /Leo changed this test case/ })).toBeVisible();
});

test("the editor never starts from a cached case, and a reload does not touch the text", async () => {
  const { handlers, calls } = fakeApi(api());
  const { user, queryClient } = openApp("/p/web/cases/TC-1", MIA);
  await screen.findByRole("heading", { name: /^TC-1/ });
  handlers[`GET ${URL}/TC-1`] = { body: { ...CASE, title: "Newer", revision: 5 } };
  await user.click(screen.getByRole("link", { name: "Edit" }));
  const title = await screen.findByLabelText("Title");
  expect(title).toHaveValue("Newer");
  await user.type(title, " text");
  handlers[`GET ${URL}/TC-1`] = { body: { ...CASE, title: "Even newer", revision: 6, is_archived: true } };
  await act(() => queryClient.invalidateQueries());
  expect(title).toHaveValue("Newer text");
  handlers[`PATCH ${URL}/TC-1`] = "never";
  await user.click(button("Save"));
  expect(sent(calls, "PATCH")).toMatchObject([{ revision: 5 }]);
  expect(title).toHaveAttribute("readonly");
});

test.each([
  ["a server that is down", "offline" as const, /did not answer/],
  ["a lost role", apiError(403, "This needs the qa_engineer role in the project."), /needs the qa_engineer role/],
])("the text stays after %s", async (_, answer, message) => {
  const { handlers } = fakeApi({ ...api(), [`PATCH ${URL}/TC-1`]: answer });
  const { user } = openApp("/p/web/cases/TC-1/edit", MIA);
  const title = await screen.findByLabelText("Title");
  await user.type(title, " now");
  if (answer !== "offline") handlers["GET /api/v1/projects"] = project("viewer");
  await user.click(button("Save"));
  expect(await screen.findByText(message)).toBeVisible();
  if (answer !== "offline") await screen.findByText(/Your role in Web shop changed/);
  expect(screen.getByLabelText("Title")).toHaveValue("Pay with a saved card now");
});

// AC9

test("archiving and restoring from the page of a case", async () => {
  const archived = { ...CASE, is_archived: true, revision: 2 };
  const { handlers, calls } = fakeApi({ ...api(), [`POST ${URL}/TC-1/archive`]: { body: archived } });
  const { user, container } = openApp("/p/web/cases", MIA);
  await user.click(await screen.findByRole("link", { name: CASE.title }));
  handlers[`GET ${URL}/TC-1`] = { body: archived };
  handlers[LIST] = page([]);
  handlers[ARCHIVE] = page([archived]);
  await user.dblClick(await screen.findByRole("button", { name: "Archive" }));
  expect(await screen.findByText(/This test case is archived/)).toBeVisible();
  expect(calls.filter(({ call }) => call.startsWith("POST"))).toHaveLength(1);
  expect(screen.queryByRole("link", { name: "Edit" })).not.toBeInTheDocument();
  await expectAccessible(container);

  await user.click(screen.getByRole("link", { name: "Test cases" }));
  expect(await screen.findByText("No test cases yet")).toBeVisible();
  await user.click(screen.getByRole("link", { name: "Archived" }));
  await user.click(await screen.findByRole("link", { name: CASE.title }));
  handlers[`POST ${URL}/TC-1/restore`] = { body: CASE };
  handlers[`GET ${URL}/TC-1`] = { body: CASE };
  await user.click(await screen.findByRole("button", { name: "Restore" }));
  expect(await screen.findByRole("link", { name: "Edit" })).toBeVisible();
  expect(screen.queryByText(/This test case is archived/)).not.toBeInTheDocument();
});

test("the editor of an archived case offers to restore it first", async () => {
  const { user } = (() => {
    fakeApi({
      ...api(),
      [`GET ${URL}/TC-1`]: { body: { ...CASE, is_archived: true, revision: 2 } },
      [`POST ${URL}/TC-1/restore`]: { body: { ...CASE, revision: 3 } },
    });
    return openApp("/p/web/cases/TC-1/edit", MIA);
  })();
  await user.click(await screen.findByRole("button", { name: "Restore" }));
  expect(await screen.findByLabelText("Title")).toHaveValue(CASE.title);
});

// AC10 and AC11

test("a lead deletes a case at version 1 after a question that names it", async () => {
  const { handlers, calls } = fakeApi({
    ...api("qa_lead"),
    [`DELETE ${URL}/TC-1`]: apiError(409, "TC-1 has earlier versions. Archive it instead."),
  });
  const { user, router, container } = openApp("/p/web/cases/TC-1", LEO);
  await user.click(await screen.findByRole("button", { name: "Delete" }));
  const dialog = within(screen.getByRole("dialog", { name: "Delete TC-1?" }));
  expect(dialog.getByText("TC-1 Pay with a saved card")).toBeVisible();
  await expectAccessible(container);
  await user.click(dialog.getByRole("button", { name: "Delete test case" }));
  expect(await dialog.findByText(/Archive it instead\./)).toBeVisible();

  handlers[`DELETE ${URL}/TC-1`] = { status: 204 };
  handlers[LIST] = page([]);
  await user.click(dialog.getByRole("button", { name: "Delete test case" }));
  expect(await screen.findByText("TC-1 was deleted.")).toBeVisible();
  expect(await screen.findByText("No test cases yet")).toBeVisible();
  expect(router.state.location.pathname).toBe("/p/web/cases");
  expect(calls.filter(({ call }) => call.startsWith("DELETE"))).toHaveLength(2);
});

test.each(["before", "after"])(
  "after a refused delete the focus stays in the page (the case reloads %s the dialog closes)",
  async (order) => {
    const { handlers } = fakeApi({
      ...api("qa_lead"),
      [`DELETE ${URL}/TC-1`]: apiError(409, "TC-1 has earlier versions. Archive it instead."),
    });
    const { user, queryClient } = openApp("/p/web/cases/TC-1", LEO);
    await user.click(await screen.findByRole("button", { name: "Delete" }));
    const changed = { body: { ...CASE, version: 2, revision: 2 } };
    handlers[`GET ${URL}/TC-1`] = order === "before" ? changed : "never";
    await user.click(button("Delete test case"));
    await screen.findByText(/Archive it instead\./);
    const gone = () => expect(screen.queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();
    // keepFocusInPage looks after 100 ms. Let each look pass before the next thing
    // happens, so that one cannot stand in for the other.
    const pause = () => act(() => new Promise((resolve) => setTimeout(resolve, 150)));
    if (order === "before") {
      await waitFor(gone);
      await pause();
    }
    await user.click(button("Cancel"));
    if (order === "after") {
      act(() => button("Delete").focus()); // Browsers do this when a dialog closes, jsdom does not.
      await pause();
      handlers[`GET ${URL}/TC-1`] = changed;
      act(() => void queryClient.invalidateQueries({ queryKey: ["project"] }));
      await waitFor(gone);
    }
    await waitFor(() => expect(screen.getByRole("main")).toHaveFocus());
  },
);

test.each([
  ["viewer", 1, []],
  ["qa_engineer", 1, ["Edit", "Archive"]],
  ["qa_lead", 1, ["Edit", "Archive", "Delete"]],
  ["admin", 1, ["Edit", "Archive", "Delete"]],
  ["admin", 2, ["Edit", "Archive"]],
])("a %s at version %i sees only what they can do", async (role, version, expected) => {
  fakeApi({ ...api(role), [`GET ${URL}/TC-1`]: { body: { ...CASE, version } } });
  const { router } = openApp("/p/web/cases/TC-1", ANA);
  await screen.findByRole("heading", { name: /^TC-1/ });
  const shown = ["Edit", "Archive", "Restore", "Delete"].filter(
    (name) => screen.queryByRole("button", { name }) ?? screen.queryByRole("link", { name }),
  );
  expect(shown).toEqual(expected);
  await act(() => router.navigate("/p/web/cases"));
  await screen.findByRole("link", { name: CASE.title });
  expect(screen.queryByRole("link", { name: "New case" }) !== null).toBe(role !== "viewer");
});

test("a viewer in the editor is told why there is no form", async () => {
  fakeApi(api("viewer"));
  const { router, container } = openApp("/p/web/cases/TC-1/edit", MIA);
  expect(await screen.findByText("You cannot edit test cases in Web shop")).toBeVisible();
  await expectAccessible(container);
  await act(() => router.navigate("/p/web/cases/new"));
  expect(await screen.findByRole("link", { name: "All test cases" })).toBeVisible();
  expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
});

// AC12

test("switching project from a case leads to the other project's list", async () => {
  fakeApi({ ...api(), "GET /api/v1/projects/2/test-cases/search?archived=false&limit=50": page([]) });
  const { user, router } = openApp("/p/web/cases/TC-1", MIA);
  await screen.findByRole("heading", { name: /^TC-1/ });
  await user.selectOptions(screen.getByLabelText("Project"), "Mobile app");
  expect(await screen.findByText("No test cases yet")).toBeVisible();
  expect(router.state.location.pathname).toBe("/p/app/cases");
});

// AC15

test("Load more brings the rest, and a failure keeps the loaded rows", async () => {
  const item = (number: number) => ({ ...CASE, key: `TC-${number}`, title: `Case ${number}` });
  const NEXT = `${LIST}&cursor=77`;
  const { handlers } = fakeApi({
    ...api(),
    [LIST]: page([item(2000), item(1999)], 2000, "77"),
    [NEXT]: apiError(500, "Something broke."),
  });
  const { user, container } = openApp("/p/web/cases", MIA);
  expect(await screen.findByText("Showing 2 of 2,000")).toHaveAttribute("role", "status");
  await expectAccessible(container);
  await user.click(button("Load more"));
  expect(await screen.findByRole("alert")).toHaveTextContent("Something broke.");
  expect(screen.getByRole("link", { name: "Case 2000" })).toBeVisible();
  handlers[NEXT] = page([item(1998)], 2000);
  await user.click(button("Try again"));
  expect(await screen.findByRole("link", { name: "Case 1998" })).toBeVisible();
  expect(screen.getByText("Showing 3 of 2,000")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
  await waitFor(() => expect(screen.getByRole("main")).toHaveFocus());
});

test("Load more works during a reload in the background, which then goes on", async () => {
  const item = (number: number) => ({ ...CASE, key: `TC-${number}`, title: `Case ${number}` });
  const { handlers, calls } = fakeApi({
    ...api(),
    [LIST]: page([item(3), item(2)], 3, "77"),
    [`${LIST}&cursor=77`]: page([item(1)], 3),
  });
  const { user, queryClient } = openApp("/p/web/cases", MIA);
  await screen.findByRole("link", { name: "Case 3" });
  handlers[LIST] = "never";
  act(() => void queryClient.invalidateQueries({ queryKey: ["project"] }));
  await waitFor(() => expect(calls.filter(({ call }) => call === LIST)).toHaveLength(2));
  handlers[LIST] = page([{ ...item(3), title: "Renamed" }, item(2)], 3, "77");
  await user.click(button("Load more"));
  expect(await screen.findByRole("link", { name: "Case 1" })).toBeVisible();
  expect(await screen.findByRole("link", { name: "Renamed" })).toBeVisible();
});

test("the list says that it loads, that it failed, and that it is empty", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const { handlers } = fakeApi({ ...api("viewer"), [LIST]: "never" });
  const { router, user, queryClient } = openApp("/p/web/cases", MIA);
  expect(await screen.findByText("Loading test cases")).toBeVisible();
  await act(() => vi.advanceTimersByTimeAsync(3100));
  expect(screen.getByText(/Waking it can take a minute/)).toBeVisible();
  handlers[LIST] = apiError(500, "Something broke.");
  act(() => queryClient.removeQueries({ queryKey: ["project"] }));
  await act(() => router.navigate("/p/web/cases?view=archived"));
  expect(await screen.findByText("No archived test cases")).toBeVisible();
  await user.click(screen.getByRole("link", { name: "Current" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Something broke.");
  handlers[LIST] = page([]);
  await user.click(button("Try again"));
  expect(await screen.findByText("No test cases yet")).toBeVisible();
  expect(screen.queryByRole("link", { name: /first case/ })).not.toBeInTheDocument();
});

// AC16

test("leaving with unsaved changes asks first, and without changes it does not", async () => {
  fakeApi(api());
  const { user, router } = openApp("/p/web/cases/TC-1/edit", MIA);
  const title = await screen.findByLabelText("Title");
  await user.type(title, "!");
  await user.click(screen.getByRole("link", { name: "Cancel" }));
  await screen.findByRole("dialog", { name: "Leave without saving?" });
  await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Cancel" }));
  expect(title).toHaveValue("Pay with a saved card!");
  await user.type(title, "{Backspace}");
  await press(user, "Add step");
  await user.click(screen.getByRole("link", { name: "Cancel" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/p/web/cases/TC-1"));
});

const signIn = async (user: ReturnType<typeof openApp>["user"], who: User) => {
  await user.type(await screen.findByLabelText("Email"), who.email);
  await user.type(screen.getByLabelText("Password"), "right{Enter}");
};
const logins = {
  "POST /api/v1/auth/login": (body: unknown) => {
    const found = [MIA, LEO].find(({ email }) => email === (body as { email: string }).email);
    return { body: { access_token: `token-of-${found?.name}`, user: found } };
  },
};
const drafts = () => Object.keys(sessionStorage).filter((key) => key.startsWith("tms.draft."));

test("text survives an expired session for the same user, and is gone once saved", async () => {
  const expired = apiError(401, "Your session has expired.");
  const { calls, handlers } = fakeApi({ ...api(), ...logins, [`PATCH ${URL}/TC-1`]: expired });
  const { user } = openApp("/p/web/cases/TC-1/edit", MIA);
  await user.type(await screen.findByLabelText("Title"), " today");
  await user.type(screen.getAllByLabelText("Action")[1] as HTMLElement, " it");
  await user.click(button("Save"));
  expect(await screen.findByText(/It is kept in this tab\. Sign in with the same account/)).toBeVisible();
  expect(screen.queryByText(/then make it again/)).not.toBeInTheDocument();

  // Leo changed the case meanwhile. The text must not be saved over that.
  handlers[`GET ${URL}/TC-1`] = { body: { ...CASE, title: "Leo's", revision: 2 } };
  await signIn(user, MIA);
  expect(await screen.findByLabelText("Title")).toHaveValue("Pay with a saved card today");
  expect(actions()).toEqual(["Open the cart", "Confirm it"]);
  expect(screen.getByText(/Your text is back/)).toBeVisible();
  handlers[`PATCH ${URL}/TC-1`] = { body: { ...CASE, revision: 3 } };
  await user.click(button("Save"));
  expect(await screen.findByRole("heading", { name: /^TC-1/ })).toBeVisible();
  expect(sent(calls, "PATCH")[1]).toMatchObject({ revision: 1, title: "Pay with a saved card today" });
  expect(drafts()).toEqual([]);
});

async function expireWhileWriting() {
  const fake = fakeApi({ ...api(), ...logins });
  const app = openApp("/p/web/cases/new", MIA);
  await app.user.type(await screen.findByLabelText("Title"), "Secret plan");
  act(() => expireSession("token-of-Mia", false));
  await screen.findByText(/session has expired/);
  expect(drafts()).toHaveLength(1);
  return { ...fake, ...app };
}

test("nobody else sees the text, and it waits for its writer", async () => {
  const { user, router } = await expireWhileWriting();
  await signIn(user, LEO);
  expect(await screen.findByLabelText("Title")).toHaveValue("");
  expect(router.state.location.pathname).toBe("/p/web/cases/new");
  await user.click(button("Sign out"));
  await signIn(user, MIA);
  await user.click(await screen.findByRole("link", { name: "New case" }));
  expect(await screen.findByLabelText("Title")).toHaveValue("Secret plan");
});

test("signing out removes the text", async () => {
  const { user } = await expireWhileWriting();
  await signIn(user, MIA);
  expect(await screen.findByLabelText("Title")).toHaveValue("Secret plan");
  await user.click(button("Sign out"));
  await user.click(await screen.findByRole("button", { name: "Leave" }));
  await screen.findByLabelText("Password");
  expect(sessionStorage).toHaveLength(0);
  await signIn(user, MIA);
  await user.click(await screen.findByRole("link", { name: "New case" }));
  expect(await screen.findByLabelText("Title")).toHaveValue("");
});

test("restored text that is changed back by hand is not kept any longer", async () => {
  const { user } = await expireWhileWriting();
  await signIn(user, MIA);
  const title = await screen.findByLabelText("Title");
  expect(drafts()).toHaveLength(1);
  await user.clear(title);
  expect(drafts()).toEqual([]);
  await user.click(screen.getByRole("link", { name: "Cancel" }));
  await user.click(await screen.findByRole("link", { name: "New case" }));
  expect(await screen.findByLabelText("Title")).toHaveValue("");
});

test("sign-in speaks of kept text only when some was kept, and not to the next session", async () => {
  const { user } = await expireWhileWriting();
  expect(screen.getByText(/It is kept in this tab/)).toHaveAttribute("role", "status");
  await signIn(user, LEO);
  await screen.findByLabelText("Title");
  act(() => expireSession("token-of-Leo", true));
  expect(await screen.findByText(/last change was not saved. Sign in, then make it again/)).toBeVisible();
  expect(screen.queryByText(/kept in this tab/)).not.toBeInTheDocument();
});

test("text that was given up does not come back", async () => {
  const { user } = await expireWhileWriting();
  await signIn(user, MIA);
  await screen.findByText(/Your text is back/);
  await user.click(screen.getByRole("link", { name: "Cancel" }));
  await user.click(await screen.findByRole("button", { name: "Leave" }));
  await user.click(await screen.findByRole("link", { name: "New case" }));
  expect(await screen.findByLabelText("Title")).toHaveValue("");
});

test("a tab opened from this one gets none of the kept text", async () => {
  sessionStorage.setItem("tms.draft.3.1.new", "{}");
  vi.stubGlobal("opener", window);
  vi.resetModules();
  await import("../../lib/draft");
  expect(drafts()).toEqual(window.history.length === 1 ? [] : ["tms.draft.3.1.new"]);
  expect(window.history.length).toBe(1);
});
