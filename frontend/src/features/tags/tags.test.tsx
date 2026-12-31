/** Slice S03: tags on a case, and the tag manager. */
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import type { UserEvent } from "@testing-library/user-event";
import { expect, test } from "vitest";
import { expireSession, type User } from "../../lib/session";
import { apiError, expectAccessible, fakeApi, NOT_REVIEWED, openApp } from "../../test/app";

const MIA: User = { id: 3, email: "mia@example.com", name: "Mia", is_superadmin: false };
const CASES = "/api/v1/projects/1/test-cases";
const TAGS = "/api/v1/projects/1/tags";
const CASE = {
  key: "TC-1",
  title: "Pay",
  preconditions: "",
  steps: [],
  priority: "high",
  kind: "manual",
  status: "active",
  tags: ["payments", "smoke"],
  is_archived: false,
  version: 1,
  revision: 1,
  created_by: "Mia",
  created_at: "2026-12-29T10:00:00Z",
  updated_by: "Mia",
  updated_at: "2026-12-29T10:00:00Z",
  review: NOT_REVIEWED,
};
const tag = (id: number, name: string, case_count = 0) => ({ id, name, case_count });
const api = (role = "qa_engineer") => ({
  "GET /api/v1/projects": { body: [{ id: 1, name: "Web shop", slug: "web", role }] },
  [`GET ${TAGS}`]: { body: [tag(1, "payments", 12), tag(2, "slow"), tag(3, "smok", 1)] },
  [`GET ${CASES}/TC-1`]: { body: CASE },
  [`GET ${CASES}/TC-1/versions`]: { body: [] },
});
const button = (name: string | RegExp) => screen.getByRole("button", { name });
/** By keyboard: here all clicks are at the same place, so the next one would look like a double click. */
const press = async (user: UserEvent, name: string) => {
  act(() => button(name).focus());
  await user.keyboard("{Enter}");
};
const chosen = () => screen.queryAllByRole("button", { name: /^Remove / }).map((b) => b.getAttribute("aria-label"));
const sent = (calls: { call: string; body: unknown }[], method: string) =>
  calls.filter(({ call }) => call.startsWith(method)).map(({ body }) => body);
const stale = apiError(409, "Leo changed this test case.", [], "stale_revision");

// AC10

test("tags are picked and typed in the editor, and a change makes no version", async () => {
  const saved = { ...CASE, revision: 2, tags: ["a", "b", "new one", "payments", "smoke test"] };
  const { calls, handlers } = fakeApi({ ...api(), [`PATCH ${CASES}/TC-1`]: { body: saved } });
  const { user, container } = openApp("/p/web/cases/TC-1/edit", MIA);
  const field = await screen.findByLabelText("Tags (optional)");
  expect(chosen()).toEqual(["Remove payments", "Remove smoke"]);
  const options = () => [...container.querySelectorAll("datalist option")].map((o) => o.getAttribute("value"));
  // What is chosen is not suggested again.
  await waitFor(() => expect(options()).toEqual(["slow", "smok"]));
  await press(user, "Remove smoke");
  // The focus goes to a neighbour, so more can be removed by keyboard.
  expect(button("Remove payments")).toHaveFocus();
  await user.type(field, "  Smoke   Test {Enter}");
  expect(field).toHaveValue("");
  await user.type(field, "PAYMENTS{Enter}");
  expect(screen.getByText("This tag is already there.")).toBeInTheDocument();
  await user.click(field);
  await user.paste("a, b, New one");
  expect(field).toHaveValue(" New one");
  expect(chosen()).toEqual(["Remove payments", "Remove smoke test", "Remove a", "Remove b"]);
  await expectAccessible(container);
  handlers[`GET ${CASES}/TC-1`] = { body: saved };
  // "New one" was typed and not added. It counts.
  await user.click(button("Save"));
  expect(await screen.findByText("The details of TC-1 were saved, without a new version.")).toBeVisible();
  expect(sent(calls, "PATCH")).toMatchObject([{ revision: 1, tags: saved.tags }]);
  const link = screen.getByRole("link", { name: "smoke test" });
  expect(link).toHaveAttribute("href", "/p/web/cases?tag=smoke+test");
});

test("Enter in a tags field without text never saves or leaves", async () => {
  const { calls } = fakeApi(api());
  const { user, router } = openApp("/p/web/cases/TC-1/edit", MIA);
  const field = await screen.findByLabelText("Tags (optional)");
  await user.type(screen.getByLabelText("Title"), " changed");
  await user.type(field, "{Enter}   {Enter}");
  expect(sent(calls, "PATCH")).toEqual([]);
  expect(router.state.location.pathname).toBe("/p/web/cases/TC-1/edit");
  // The browser still gets the key itself, which picks a tag from its open list.
  expect(fireEvent.keyDown(field, { key: "Enter" })).toBe(true);
  // Enter in the title still saves.
  await user.type(screen.getByLabelText("Title"), "{Enter}");
  await waitFor(() => expect(sent(calls, "PATCH")).toHaveLength(1));
});

test("a double click on a tag removes only that one", async () => {
  fakeApi(api());
  const { user } = openApp("/p/web/cases/TC-1/edit", MIA);
  await screen.findByLabelText("Tags (optional)");
  // The next tag moves under the pointer, and gets the second click.
  await user.click(button("Remove payments"));
  await user.click(button("Remove smoke"));
  expect(chosen()).toEqual(["Remove smoke"]);
  expect(button("Remove smoke")).toHaveFocus();
});

test("too long and too many tags are refused at the field, and the text stays", async () => {
  const many = Array.from({ length: 20 }, (_, i) => `t${i}`);
  const { calls } = fakeApi({ ...api(), [`GET ${CASES}/TC-1`]: { body: { ...CASE, tags: many } } });
  const { user } = openApp("/p/web/cases/TC-1/edit", MIA);
  const field = await screen.findByLabelText("Tags (optional)");
  await user.type(field, "more{Enter}");
  expect(field).toHaveAccessibleDescription(expect.stringContaining("At most 20 tags"));
  await press(user, "Remove t0");
  await user.clear(field);
  await user.type(field, `${"x".repeat(51)}{Enter}`);
  expect(field).toHaveAccessibleDescription(expect.stringContaining("at most 50 characters"));
  await user.click(button("Save"));
  expect(field).toHaveFocus();
  expect(sent(calls, "PATCH")).toEqual([]);
});

test("what the server says about one tag is shown at the field", async () => {
  fakeApi({
    ...api(),
    [`PATCH ${CASES}/TC-1`]: apiError(422, "Some fields are not valid.", [
      { field: "tags.1", message: "This contains a character that cannot be stored." },
    ]),
  });
  const { user } = openApp("/p/web/cases/TC-1/edit", MIA);
  const field = await screen.findByLabelText("Tags (optional)");
  await user.type(field, "odd{Enter}");
  await user.click(button("Save"));
  await waitFor(() =>
    expect(field).toHaveAccessibleDescription(expect.stringContaining("cannot be stored")),
  );
  await waitFor(() => expect(field).toHaveFocus());
});

test("tags that only the other one changed are kept when mine replaces the text", async () => {
  const theirs = { ...CASE, revision: 2, updated_by: "Leo", tags: ["smoke test"] };
  const { calls, handlers } = fakeApi({ ...api(), [`PATCH ${CASES}/TC-1`]: stale });
  const { user } = openApp("/p/web/cases/TC-1/edit", MIA);
  await user.type(await screen.findByLabelText("Title"), "!");
  handlers[`GET ${CASES}/TC-1`] = { body: theirs };
  await user.click(button("Save"));
  const panel = await screen.findByRole("region", { name: /Leo changed this test case/ });
  expect(panel).toHaveTextContent(
    "The tags were set to smoke test. You had not changed them, so they stay that way",
  );
  expect(chosen()).toEqual(["Remove smoke test"]);
  handlers[`PATCH ${CASES}/TC-1`] = { body: { ...theirs, title: "Pay!", version: 2, revision: 3 } };
  await user.click(button("Replace with mine"));
  await screen.findByText("TC-1 was saved as version 2.");
  expect(sent(calls, "PATCH")[1]).toMatchObject({ revision: 2, title: "Pay!", tags: ["smoke test"] });
});

test("tags that both changed are both shown, and hers win", async () => {
  const theirs = { ...CASE, revision: 2, updated_by: "Leo", tags: ["renamed", "smoke"] };
  const { calls, handlers } = fakeApi({ ...api(), [`PATCH ${CASES}/TC-1`]: stale });
  const { user } = openApp("/p/web/cases/TC-1/edit", MIA);
  await user.type(await screen.findByLabelText("Tags (optional)"), "mine");
  handlers[`GET ${CASES}/TC-1`] = { body: theirs };
  await user.click(button("Save"));
  const panel = await screen.findByRole("region", { name: /Leo changed this test case/ });
  expect(panel).toHaveTextContent(
    "The tags were set to renamed, smoke, and yours are mine, payments, smoke. Yours replace them",
  );
  handlers[`PATCH ${CASES}/TC-1`] = { body: { ...CASE, revision: 3 } };
  await user.click(button("Replace with mine"));
  await waitFor(() => expect(sent(calls, "PATCH")).toHaveLength(2));
  expect(sent(calls, "PATCH")[1]).toMatchObject({ revision: 2, tags: ["mine", "payments", "smoke"] });
});

test("tags survive an expired session, also one that was only typed", async () => {
  fakeApi({
    ...api(),
    "POST /api/v1/auth/login": { body: { access_token: "new", user: MIA } },
  });
  const { user } = openApp("/p/web/cases/TC-1/edit", MIA);
  await screen.findByRole("button", { name: "Remove payments" });
  await press(user, "Remove payments");
  await user.type(screen.getByLabelText("Tags (optional)"), "one{Enter}half");
  act(() => expireSession("token-of-Mia", false));
  await user.type(await screen.findByLabelText("Email"), "mia@example.com");
  await user.type(screen.getByLabelText("Password"), "x{Enter}");
  expect(await screen.findByText(/Your text is back/)).toBeVisible();
  expect(chosen()).toEqual(["Remove smoke", "Remove one"]);
  expect(screen.getByLabelText("Tags (optional)")).toHaveValue("half");
});

test("text kept by the version without tags still opens, with the saved tags", async () => {
  fakeApi(api());
  const values = { ...CASE, tags: undefined, title: "Kept" };
  const base = { revision: 1, version: 1, created_at: CASE.created_at };
  sessionStorage.setItem(
    "tms.draft.3.1.TC-1",
    JSON.stringify({ base, started: { ...values, title: "Pay" }, values, own: [], changed: [] }),
  );
  openApp("/p/web/cases/TC-1/edit", MIA);
  expect(await screen.findByLabelText("Title")).toHaveValue("Kept");
  expect(chosen()).toEqual(["Remove payments", "Remove smoke"]);
});

// The tag manager: AC12, AC13 and AC14

test("the tag list leads to the cases, and offers each role what it may do", async () => {
  fakeApi(api("qa_lead"));
  const { container, unmount } = openApp("/p/web/tags", MIA);
  const link = await screen.findByRole("link", { name: "payments" });
  expect(link).toHaveAttribute("href", "/p/web/cases?tag=payments");
  expect(screen.getByRole("cell", { name: "12" })).toBeVisible();
  expect(button("Rename smok")).toBeVisible();
  expect(button("Delete smok")).toBeVisible();
  await expectAccessible(container);
  unmount();

  fakeApi(api("qa_engineer"));
  const second = openApp("/p/web/tags", MIA);
  await screen.findByRole("link", { name: "payments" });
  expect(button("New tag")).toBeVisible();
  expect(screen.queryByRole("button", { name: /Rename|Delete/ })).not.toBeInTheDocument();
  second.unmount();

  fakeApi(api("viewer"));
  openApp("/p/web/tags", MIA);
  await screen.findByRole("link", { name: "payments" });
  expect(screen.queryByRole("button", { name: /New|Rename|Delete/ })).not.toBeInTheDocument();
});

test("a rename shows at once, and a taken name is explained at the field", async () => {
  const taken = "This project already has the tag slow.";
  const { handlers, calls } = fakeApi({
    ...api("qa_lead"),
    [`PATCH ${TAGS}/3`]: apiError(409, taken, [{ field: "name", message: taken }], "conflict"),
  });
  const { user } = openApp("/p/web/tags", MIA);
  await user.click(await screen.findByRole("button", { name: "Rename smok" }));
  const dialog = within(screen.getByRole("dialog", { name: "Rename smok" }));
  const name = dialog.getByLabelText("Name");
  expect(name).toHaveValue("smok");
  expect(name).toHaveAccessibleDescription(expect.stringContaining("1 case will show the new name"));
  await user.clear(name);
  await user.type(name, "a,b{Enter}");
  expect(name).toHaveAccessibleDescription(expect.stringContaining("cannot contain a comma"));
  await user.clear(name);
  await user.type(name, "slow{Enter}");
  await waitFor(() => expect(name).toHaveAccessibleDescription(expect.stringContaining(taken)));
  handlers[`PATCH ${TAGS}/3`] = { body: tag(3, "a smoke test", 1) };
  handlers[`GET ${TAGS}`] = "never";
  await user.clear(name);
  await user.type(name, "A smoke test");
  await user.dblClick(dialog.getByRole("button", { name: "Rename" }));
  expect(await screen.findByText("smok is now a smoke test.")).toBeVisible();
  const links = screen.getAllByRole("link").map((l) => l.textContent);
  expect(links.slice(-3)).toEqual(["a smoke test", "payments", "slow"]);
  expect(sent(calls, "PATCH")).toHaveLength(2);
});

test("a tag in use is deleted after a message with the number of cases", async () => {
  const { calls, handlers } = fakeApi({
    ...api("qa_lead"),
    [`DELETE ${TAGS}/1?remove_from_cases=true`]: { status: 204 },
  });
  const { user } = openApp("/p/web/tags", MIA);
  await user.click(await screen.findByRole("button", { name: "Delete payments" }));
  const dialog = within(screen.getByRole("dialog", { name: "Delete payments?" }));
  expect(dialog.getByText("12 cases have this tag.")).toBeVisible();
  expect(dialog.getByText(/archived ones included. No test case is deleted/)).toBeVisible();
  expect(calls.some(({ call }) => call.startsWith("DELETE"))).toBe(false);
  handlers[`GET ${TAGS}`] = "never";
  await user.dblClick(dialog.getByRole("button", { name: "Delete and remove from cases" }));
  expect(await screen.findByText("payments was deleted.")).toBeVisible();
  expect(screen.queryByRole("link", { name: "payments" })).not.toBeInTheDocument();
  expect(sent(calls, "DELETE")).toHaveLength(1);
  await waitFor(() => expect(screen.getByRole("main")).toHaveFocus());
});

test("a tag that got a case meanwhile asks again, and a double click never confirms that", async () => {
  const message = "2 cases have this tag. Confirm that it should be removed from them.";
  const { calls } = fakeApi({
    ...api("qa_lead"),
    [`DELETE ${TAGS}/2`]: apiError(409, message, [], "conflict"),
    [`DELETE ${TAGS}/2?remove_from_cases=true`]: { status: 204 },
  });
  const { user } = openApp("/p/web/tags", MIA);
  await user.click(await screen.findByRole("button", { name: "Delete slow" }));
  await user.click(button("Delete tag"));
  expect(await screen.findByText(message)).toBeVisible();
  // The second click of a double click, at the same place.
  fireEvent.click(button("Delete and remove from cases"), { detail: 2 });
  await act(() => new Promise((resolve) => setTimeout(resolve, 50)));
  expect(sent(calls, "DELETE")).toHaveLength(1);
  await act(() => new Promise((resolve) => setTimeout(resolve, 600)));
  await user.click(button("Delete and remove from cases"));
  expect(await screen.findByText("slow was deleted.")).toBeVisible();
});

test("the tag manager says that it loads, that it failed, and what tags are for", async () => {
  const { handlers } = fakeApi({ ...api(), [`GET ${TAGS}`]: apiError(500, "It broke.") });
  const { user } = openApp("/p/web/tags", MIA);
  expect(await screen.findByText("Loading tags")).toBeVisible();
  await screen.findByText("It broke.");
  handlers[`GET ${TAGS}`] = { body: [] };
  await user.click(button("Try again"));
  expect(await screen.findByText("No tags yet")).toBeVisible();
  expect(screen.getByText(/Tags group test cases/)).toBeVisible();

  handlers[`POST ${TAGS}`] = { status: 201, body: tag(9, "smoke") };
  handlers[`GET ${TAGS}`] = "never";
  await user.click(button("New tag"));
  await user.type(screen.getByLabelText("Name"), "Smoke{Enter}");
  expect(await screen.findByText("smoke was created.")).toBeVisible();
  expect(screen.getByRole("link", { name: "smoke" })).toBeVisible();
});
