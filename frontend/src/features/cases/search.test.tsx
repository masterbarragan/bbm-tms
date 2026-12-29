/** Slice S03: finding cases, changing tags of many, and quick search. */
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import type { User } from "../../lib/session";
import { apiError, expectAccessible, fakeApi, openApp } from "../../test/app";

const MIA: User = { id: 3, email: "mia@example.com", name: "Mia", is_superadmin: false };
const URL = "/api/v1/projects/1/test-cases";
const item = (number: number, title = `Case ${number}`, tags: string[] = []) => ({
  key: `TC-${number}`,
  title,
  priority: "high",
  kind: "manual",
  status: "active",
  tags,
  is_archived: false,
  version: 1,
  revision: 1,
  created_by: "Mia",
  created_at: "2026-12-29T10:00:00Z",
  updated_by: "Mia",
  updated_at: "2026-12-29T10:00:00Z",
});
const page = (items: unknown[], total = items.length, next_cursor: string | null = null) => ({
  body: { items, total, next_cursor },
});
const search = (rest = "", archived = false) =>
  `GET ${URL}/search?archived=${archived}&limit=50${rest && `&${rest}`}`;
const quick = (q: string) => `GET ${URL}/search?archived=false&limit=8&q=${q}`;
const tag = (id: number, name: string, case_count = 1) => ({ id, name, case_count });
const api = (role = "qa_engineer") => ({
  "GET /api/v1/projects": { body: [{ id: 1, name: "Web shop", slug: "web", role }] },
  "GET /api/v1/projects/1/tags": { body: [tag(1, "old"), tag(2, "payments"), tag(3, "smoke")] },
  [search()]: page([item(3, "Three", ["old"]), item(2, "Two", ["old"]), item(1, "One")]),
});
const button = (name: string | RegExp) => screen.getByRole("button", { name });
const keys = () =>
  screen.queryAllByRole("row").flatMap((row) => row.querySelector(".case-key")?.textContent ?? []);
const showsKeys = (...expected: string[]) => waitFor(() => expect(keys()).toEqual(expected));
const later = () => {
  let answer: (reply: { body: unknown }) => void = () => {};
  const promise = new Promise<{ body: unknown }>((resolve) => {
    answer = resolve;
  });
  return { promise, answer: async (body: { body: unknown }) => act(async () => answer(body)) };
};

// AC5: words, filters and order in the address

test("words are searched after a pause, and the address keeps them", async () => {
  const { calls } = fakeApi({ ...api(), [search("q=saved+card")]: page([item(1, "Pay")]) });
  const { user, router } = openApp("/p/web/cases", MIA);
  await showsKeys("TC-3", "TC-2", "TC-1");
  await user.type(screen.getByLabelText("Search by key or words"), "saved card ");
  await showsKeys("TC-1");
  expect(router.state.location.search).toBe("?q=saved+card");
  expect(screen.getByLabelText("Search by key or words")).toHaveValue("saved card ");
  // One request for the text, not one for each letter.
  expect(calls.filter(({ call }) => call.includes("/search?"))).toHaveLength(2);
  expect(screen.getByText("Showing 1 of 1")).toHaveAttribute("role", "status");
  expect(screen.getByLabelText("Sort by")).toHaveDisplayValue("Best match");
});

test("a shared link shows the same list, and unknown values in it are ignored", async () => {
  const query =
    "q=card&tags=smoke&tags=old&tag_match=any&priority=high&priority=critical&kind=manual&status=draft&sort=title";
  fakeApi({ ...api(), [search(query, true)]: page([item(9)]) });
  const { container } = openApp(
    "/p/web/cases?q=card&tag=Smoke&tag=old&match=any&priority=critical&priority=high&priority=urgent&kind=manual&status=draft&sort=title&view=archived&x=1",
    MIA,
  );
  await showsKeys("TC-9");
  expect(button("Filters (6)")).toHaveAttribute("aria-expanded", "true");
  expect(screen.getByLabelText("High")).toBeChecked();
  expect(screen.getByLabelText("Low")).not.toBeChecked();
  expect(screen.getByLabelText("Cases need")).toHaveValue("any");
  expect(screen.getByLabelText("Sort by")).toHaveValue("title");
  // No checkboxes for cases that cannot change.
  expect(screen.queryByLabelText("Select TC-9")).not.toBeInTheDocument();
  await expectAccessible(container);
});

test("filters add up, and clearing them brings everything back", async () => {
  fakeApi({
    ...api(),
    [search("priority=high")]: page([item(1), item(2)]),
    [search("priority=high&priority=critical")]: page([item(1), item(2), item(4)]),
    [search("tags=smoke&priority=high&priority=critical")]: page([item(4)]),
    [search("tags=smoke&tags=old&priority=high&priority=critical")]: page([]),
    [search("tags=smoke&tags=old&tag_match=any&priority=high&priority=critical")]: page([item(1), item(4)]),
  });
  const { user, router } = openApp("/p/web/cases", MIA);
  await showsKeys("TC-3", "TC-2", "TC-1");
  await user.click(button("Filters"));
  await user.click(screen.getByLabelText("High"));
  await showsKeys("TC-1", "TC-2");
  await user.click(screen.getByLabelText("Critical"));
  await showsKeys("TC-1", "TC-2", "TC-4");
  await user.type(screen.getByLabelText("With tags"), "Smoke{Enter}");
  await showsKeys("TC-4");
  await user.type(screen.getByLabelText("With tags"), "old{Enter}");
  expect(await screen.findByText("No cases match")).toBeVisible();
  expect(screen.getByText("0 test cases")).toHaveAttribute("role", "status");
  await user.selectOptions(screen.getByLabelText("Cases need"), "Any of these tags");
  await showsKeys("TC-1", "TC-4");
  expect(router.state.location.search).toBe(
    "?tag=smoke&tag=old&match=any&priority=high&priority=critical",
  );
  await user.click(button("Clear filters"));
  await showsKeys("TC-3", "TC-2", "TC-1");
  expect(router.state.location.search).toBe("");
  expect(screen.queryByRole("button", { name: "Clear filters" })).not.toBeInTheDocument();
  await waitFor(() => expect(button("Filters")).toHaveFocus());
});

test("two quick changes both count", async () => {
  fakeApi({ ...api(), [search("priority=low&kind=manual")]: page([item(7)]), [search("priority=low")]: "never" });
  const { user } = openApp("/p/web/cases", MIA);
  await user.click(await screen.findByRole("button", { name: "Filters" }));
  // The second comes before the page had a pause to show the first.
  act(() => {
    screen.getByLabelText("Low").click();
    screen.getByLabelText("Manual").click();
  });
  await showsKeys("TC-7");
});

test("typing goes on during a search, and Clear also empties words not searched yet", async () => {
  fakeApi({
    ...api(),
    [search("q=pay")]: "never",
    [search("q=pay+card")]: page([item(5)]),
  });
  const { user, router } = openApp("/p/web/cases", MIA);
  const field = await screen.findByLabelText("Search by key or words");
  await user.type(field, "pay");
  await waitFor(() => expect(router.state.location.search).toBe("?q=pay"));
  await user.type(field, " card");
  expect(field).toHaveValue("pay card");
  await showsKeys("TC-5");
  expect(field).toHaveValue("pay card");
  await user.type(field, "s");
  await user.click(button("Clear filters"));
  await showsKeys("TC-3", "TC-2", "TC-1");
  expect(screen.getByLabelText("Search by key or words")).toHaveValue("");
  await new Promise((resolve) => setTimeout(resolve, 400));
  expect(router.state.location.search).toBe("");
});

test("Clear also empties words when only another filter is in the address", async () => {
  fakeApi({ ...api(), [search("priority=low")]: page([item(1)]) });
  const { router } = openApp("/p/web/cases?priority=low", MIA);
  await showsKeys("TC-1");
  const field = () => screen.getByLabelText("Search by key or words");
  fireEvent.change(field(), { target: { value: "pay" } });
  fireEvent.click(button("Clear filters"));
  expect(field()).toHaveValue("");
  await showsKeys("TC-3", "TC-2", "TC-1");
  await act(() => new Promise((resolve) => setTimeout(resolve, 400)));
  expect(router.state.location.search).toBe("");
});

test("earlier results stay, marked as updating, until the new ones are there", async () => {
  const slow = later();
  fakeApi({ ...api(), [search("q=x")]: () => slow.promise, [search("q=x", true)]: "never" });
  const { user } = openApp("/p/web/cases", MIA);
  await showsKeys("TC-3", "TC-2", "TC-1");
  await user.click(screen.getByLabelText("Select TC-1"));
  await user.type(screen.getByLabelText("Search by key or words"), "x{Enter}");
  expect(await screen.findByText("Updating the list")).toBeVisible();
  expect(keys()).toEqual(["TC-3", "TC-2", "TC-1"]);
  expect(screen.getByRole("table").parentElement).toHaveAttribute("aria-busy", "true");
  expect(screen.queryByText(/^Showing/)).not.toBeInTheDocument();
  await slow.answer(page([item(1)]));
  await showsKeys("TC-1");
  expect(screen.queryByText("Updating the list")).not.toBeInTheDocument();
  // The selection went with the filters it was made with.
  expect(screen.getByLabelText("Select TC-1")).not.toBeChecked();
  // The other tab never starts with rows of this one.
  await user.click(screen.getByRole("link", { name: "Archived" }));
  expect(await screen.findByText("Loading test cases")).toBeVisible();
  expect(keys()).toEqual([]);
});

test("a failed search keeps the filters, and can be tried again", async () => {
  const { handlers } = fakeApi({ ...api(), [search("q=x")]: apiError(500, "It broke.") });
  const { user } = openApp("/p/web/cases?q=x", MIA);
  await screen.findByText("It broke.");
  expect(screen.getByLabelText("Search by key or words")).toHaveValue("x");
  handlers[search("q=x")] = page([item(1)]);
  await user.click(button("Try again"));
  await showsKeys("TC-1");
});

test("Load more and Back work with filters, and no case is shown twice", async () => {
  const more = search("q=pay&cursor=abc%3D");
  const { calls } = fakeApi({
    ...api(),
    [search("q=pay")]: page([item(5), item(4)], 3, "abc="),
    // TC-4 moved to the second page meanwhile.
    [more]: page([item(4), item(1)], 3),
    [`GET ${URL}/TC-1`]: { body: { ...item(1), preconditions: "", steps: [] } },
    [`GET ${URL}/TC-1/versions`]: { body: [] },
  });
  const { user, router } = openApp("/p/web/cases?q=pay", MIA);
  await showsKeys("TC-5", "TC-4");
  await user.click(button("Load more"));
  await showsKeys("TC-5", "TC-4", "TC-1");
  expect(screen.getByText("Showing 3 of 3")).toBeVisible();
  await user.click(screen.getByRole("link", { name: "Case 1" }));
  await screen.findByRole("heading", { name: "TC-1 Case 1" });
  await act(() => router.navigate(-1));
  // At once, and complete, so the browser can return to the old place.
  expect(keys()).toEqual(["TC-5", "TC-4", "TC-1"]);
  expect(screen.getByLabelText("Search by key or words")).toHaveValue("pay");
  expect(calls.filter(({ call }) => call === more)).toHaveLength(1);
});

test("the search field follows a link and Back", async () => {
  fakeApi({ ...api(), [search("q=one")]: page([item(1)]), [search("q=two")]: page([item(2)]) });
  const { router, user } = openApp("/p/web/cases", MIA);
  const field = await screen.findByLabelText("Search by key or words");
  await user.type(field, "one{Enter}");
  await showsKeys("TC-1");
  await act(() => router.navigate("/p/web/cases?q=two"));
  expect(field).toHaveValue("two");
  await showsKeys("TC-2");
  await act(() => router.navigate(-1));
  expect(field).toHaveValue("one");
  await showsKeys("TC-1");
});

test("changing a filter leaves the reader in place, and another page starts at its top", async () => {
  const scroll = vi.spyOn(window, "scrollTo");
  fakeApi({ ...api(), [search("priority=low")]: page([item(1)]) });
  const { user } = openApp("/p/web/cases", MIA);
  await user.click(await screen.findByRole("button", { name: "Filters" }));
  scroll.mockClear();
  await user.click(screen.getByLabelText("Low"));
  await showsKeys("TC-1");
  expect(scroll).not.toHaveBeenCalled();
  await user.click(screen.getByRole("link", { name: "Tags" }));
  expect(scroll).toHaveBeenCalledWith(0, 0);
});

// AC11: many at once

test("tags of the selected cases change together, and the message says what happened", async () => {
  let reloads = 0;
  const base = api();
  const { calls, handlers } = fakeApi({
    ...base,
    [`POST ${URL}/bulk-tags`]: { body: { changed: 28, unchanged: 2 } },
  });
  const { user } = openApp("/p/web/cases", MIA);
  await showsKeys("TC-3", "TC-2", "TC-1");
  await user.click(screen.getByLabelText("Select TC-1"));
  expect(screen.getByLabelText("Select all shown")).toBePartiallyChecked();
  await user.click(screen.getByLabelText("Select all shown"));
  await user.click(screen.getByLabelText("Select TC-2"));
  expect(screen.getByText("2 cases selected.")).toBeVisible();
  // However slow the reload is, the change shows at once.
  handlers[search()] = () => {
    reloads += 1;
    return "never";
  };
  await user.click(button("Change tags"));
  const dialog = within(screen.getByRole("dialog", { name: "Change tags of 2 cases" }));
  await user.type(dialog.getByLabelText("Add tags"), "Regression{Enter}more");
  // Typed and not added, which counts too.
  await user.type(dialog.getByLabelText("Remove tags"), "old");
  await expectAccessible(screen.getByRole("dialog"));
  await user.dblClick(dialog.getByRole("button", { name: "Change tags" }));
  expect(await screen.findByText("28 cases changed, 2 already fit.")).toBeVisible();
  expect(calls.filter(({ call }) => call.startsWith("POST")).map(({ body }) => body)).toEqual([
    { keys: ["TC-3", "TC-1"], add: ["regression", "more"], remove: ["old"] },
  ]);
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  const row = screen.getByRole("link", { name: "Three" }).closest("tr") as HTMLElement;
  expect(within(row).getAllByRole("listitem").map((li) => li.textContent)).toEqual(["more", "regression"]);
  expect(reloads).toBe(1);
  expect(screen.queryByText(/selected/)).not.toBeInTheDocument();
  await waitFor(() => expect(screen.getByRole("main")).toHaveFocus());
});

test("a refused change keeps what was chosen and says why", async () => {
  const { calls } = fakeApi({
    ...api(),
    [`POST ${URL}/bulk-tags`]: apiError(409, "Archived cases cannot change: TC-1. Nothing was changed."),
  });
  const { user } = openApp("/p/web/cases", MIA);
  await user.click(await screen.findByLabelText("Select TC-1"));
  await user.click(button("Change tags"));
  const dialog = within(screen.getByRole("dialog"));
  await user.click(dialog.getByRole("button", { name: "Change tags" }));
  expect(dialog.getByLabelText("Add tags")).toHaveAccessibleDescription("Fill in this field.");
  expect(calls.some(({ call }) => call.startsWith("POST"))).toBe(false);
  await user.type(dialog.getByLabelText("Add tags"), "new{Enter}");
  await user.click(dialog.getByRole("button", { name: "Change tags" }));
  expect(await dialog.findByText(/TC-1. Nothing was changed/)).toBeVisible();
  expect(dialog.getByRole("button", { name: "Remove new" })).toBeVisible();
  await user.click(dialog.getByRole("button", { name: "Cancel" }));
  expect(screen.getByLabelText("Select TC-1")).toBeChecked();
});

test("a viewer sees tags and filters, but nothing to change them", async () => {
  fakeApi(api("viewer"));
  openApp("/p/web/cases", MIA);
  await showsKeys("TC-3", "TC-2", "TC-1");
  expect(screen.getAllByText("old")).toHaveLength(2);
  expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
  expect(button("Filters")).toBeVisible();
});

// AC9: quick search

test("Ctrl+K finds a case by keyboard alone, and Escape gives the focus back", async () => {
  fakeApi({
    ...api(),
    [quick("ca")]: page([item(1, "Card one"), item(2, "Card two")], 30),
    [`GET ${URL}/TC-2`]: { body: { ...item(2, "Card two"), preconditions: "", steps: [] } },
    [`GET ${URL}/TC-2/versions`]: { body: [] },
  });
  const { user, router } = openApp("/p/web/cases", MIA);
  await showsKeys("TC-3", "TC-2", "TC-1");
  await user.keyboard("{Control>}k{/Control}");
  const box = screen.getByRole("combobox", { name: "Key or words" });
  expect(box).toHaveFocus();
  // In a search field, browsers use the first Escape to empty it, and the dialog stays.
  expect(box).toHaveAttribute("type", "text");
  expect(screen.getByText(/Type a key such as TC-1/)).toBeVisible();
  await user.keyboard("ca");
  expect(screen.getByText("Searching")).toBeVisible();
  const options = await within(screen.getByRole("dialog")).findAllByRole("option");
  expect(options.map((option) => option.textContent)).toEqual(["TC-1 Card one", "TC-2 Card two"]);
  expect(box).toHaveAttribute("aria-activedescendant", options[0]?.id);
  await expectAccessible(screen.getByRole("dialog"));
  await user.keyboard("{ArrowDown}");
  expect(options[1]).toHaveAttribute("aria-selected", "true");
  await user.keyboard("{ArrowDown}{ArrowUp}{Enter}");
  expect(await screen.findByRole("heading", { name: "TC-2 Card two" })).toBeVisible();
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(router.state.location.pathname).toBe("/p/web/cases/TC-2");
  await waitFor(() => expect(screen.getByRole("main")).toHaveFocus());

  await user.keyboard("{Meta>}k{/Meta}");
  // Escape in a browser: jsdom does not send this by itself.
  fireEvent(screen.getByRole("dialog"), new Event("cancel", { cancelable: true }));
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("an older answer never replaces a newer one", async () => {
  const old = later();
  fakeApi({ ...api(), [quick("a")]: () => old.promise, [quick("ab")]: page([item(2, "Newer")]) });
  const { user } = openApp("/p/web/tags", MIA);
  await user.click(await screen.findByRole("button", { name: "Search" }));
  await user.keyboard("a");
  await act(() => new Promise((resolve) => setTimeout(resolve, 250)));
  await user.keyboard("b");
  expect(await screen.findByRole("option", { name: "TC-2 Newer" })).toBeVisible();
  await old.answer(page([item(1, "Older")]));
  expect(within(screen.getByRole("dialog")).getAllByRole("option").map((option) => option.textContent)).toEqual(["TC-2 Newer"]);
});

test("Enter before the answer opens the best match once it is there", async () => {
  const complaints = vi.spyOn(console, "error");
  const slow = later();
  fakeApi({
    ...api(),
    [quick("tc-7")]: () => slow.promise,
    [`GET ${URL}/TC-7`]: { body: { ...item(7), preconditions: "", steps: [] } },
    [`GET ${URL}/TC-7/versions`]: { body: [] },
  });
  const { user, router } = openApp("/p/web/cases", MIA);
  await user.click(await screen.findByRole("button", { name: "Search" }));
  await user.keyboard("tc-7{Enter}");
  await slow.answer(page([item(7), item(70)]));
  await waitFor(() => expect(router.state.location.pathname).toBe("/p/web/cases/TC-7"));
  await waitFor(() => expect(screen.getByRole("main")).toHaveFocus());
  expect(complaints).not.toHaveBeenCalled();
});

test("quick search says when nothing matches or the search failed, and leads to the full list", async () => {
  const { handlers } = fakeApi({
    ...api(),
    [quick("zebra")]: apiError(500, "It broke."),
    [search("q=zebra")]: page([]),
  });
  const { user, router } = openApp("/p/web/tags", MIA);
  await user.click(await screen.findByRole("button", { name: "Search" }));
  await user.keyboard("zebra");
  expect(await screen.findByText("Search failed. Try again.")).toBeVisible();
  handlers[quick("zebra")] = page([]);
  await user.click(button("Try again"));
  expect(await screen.findByText("No cases match “zebra”.")).toBeVisible();
  expect(screen.getByRole("combobox", { name: "Key or words" })).toHaveFocus();
  await user.click(button("See all results"));
  expect(router.state.location.pathname + router.state.location.search).toBe("/p/web/cases?q=zebra");
  expect(await screen.findByLabelText("Search by key or words")).toHaveValue("zebra");
});

test("Ctrl+K does not open on top of another dialog", async () => {
  fakeApi(api());
  const { user } = openApp("/p/web/tags", MIA);
  await user.click(await screen.findByRole("button", { name: "New tag" }));
  await user.keyboard("{Control>}k{/Control}");
  expect(screen.getAllByRole("dialog")).toHaveLength(1);
});
