import { act, screen, waitFor, within } from "@testing-library/react";
import type { UserEvent } from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import type { User } from "../../lib/session";
import { apiError, expectAccessible, fakeApi, NOT_REVIEWED, openApp } from "../../test/app";

const MIA: User = { id: 3, email: "mia@example.com", name: "Mia", is_superadmin: false };
const LEO: User = { id: 2, email: "leo@example.com", name: "Leo", is_superadmin: false };
const AT = "2026-12-29T10:00:00Z";
/** When a new case got the key of a deleted one. */
const LATER = "2026-12-30T10:00:00Z";
const step = (action: string, expected = "") => ({ action, data: "", expected });
const WAITING = {
  ...NOT_REVIEWED,
  status: "pending",
  submitted_by: "Mia",
  submitted_at: "2026-12-29T11:00:00Z",
};
const APPROVED = {
  ...NOT_REVIEWED,
  status: "approved",
  approved_version: 2,
  approved_by: "Leo Lead",
  approved_at: "2026-12-29T12:00:00Z",
};
const CASE = {
  key: "TC-1",
  title: "Pay with a saved card",
  preconditions: "One saved card.",
  steps: [step("Open the cart"), step("Select Pay now", "The order is made")],
  priority: "high",
  kind: "manual",
  status: "active",
  tags: [] as string[],
  is_archived: false,
  version: 2,
  revision: 4,
  created_by: "Mia",
  created_at: AT,
  updated_by: "Mia",
  updated_at: AT,
  review: WAITING as typeof NOT_REVIEWED | typeof WAITING | typeof APPROVED,
};
const VERSIONS: Record<number, object> = {
  1: { version: 1, title: "Pay with a card", preconditions: "", steps: [step("Open the cart")] },
  2: { version: 2, title: CASE.title, preconditions: CASE.preconditions, steps: CASE.steps },
  3: {
    version: 3,
    title: "Pay with a stored card",
    preconditions: CASE.preconditions,
    steps: CASE.steps,
  },
};
const waiting = (key: string, submitted_at = WAITING.submitted_at) => ({
  key,
  title: `Title of ${key}`,
  priority: "high",
  version: 2,
  approved_version: null as number | null,
  submitted_by: "Mia",
  submitted_at,
});
const queue = (...items: unknown[]) => ({ body: { items, total: items.length, next_cursor: null } });
const made = (action: string, comment = "", version = 2, id = 1) => ({
  id,
  version,
  action,
  comment,
  by_author: false,
  created_by: action === "submitted" ? "Mia" : "Leo Lead",
  created_at: APPROVED.approved_at,
});
const P = "/api/v1/projects/1";
const ONE = `${P}/test-cases/TC-1`;
const QUEUE = `GET ${P}/reviews/queue?limit=50`;
const COUNT = `GET ${P}/reviews/queue?limit=1`;
const api = (role = "qa_lead", item: object = CASE) => ({
  "GET /api/v1/projects": { body: [{ id: 1, name: "Web shop", slug: "web", role }] },
  [`GET ${P}/tags`]: { body: [] },
  [`GET ${ONE}`]: { body: item },
  [`GET ${ONE}/versions`]: {
    body: [3, 2, 1]
      .filter((version) => version <= (item as typeof CASE).version)
      .map((version) => ({ version, title: "T", created_by: "Mia", created_at: AT })),
  },
  ...Object.fromEntries(
    [1, 2, 3].map((version) => [
      `GET ${ONE}/versions/${version}`,
      { body: { ...VERSIONS[version], created_by: "Mia", created_at: AT } },
    ]),
  ),
  [`GET ${ONE}/reviews`]: { body: [made("submitted", "New payment flow")] },
  [QUEUE]: queue(waiting("TC-1"), waiting("TC-5", "2026-12-29T11:30:00Z")),
  [COUNT]: { body: { items: [waiting("TC-1")], total: 2, next_cursor: "more" } },
});
/** An answer that arrives when the test says so. */
function later(reply: { status?: number; body: unknown }) {
  let answer = () => {};
  const waits = new Promise<typeof reply>((resolve) => (answer = () => resolve(reply)));
  return { handler: () => waits, arrive: () => act(async () => answer()) };
}
type Queries = { invalidateQueries: () => Promise<void> };
/** The case changes on the server, and the page hears of it. */
const reload = (queryClient: Queries) => act(() => queryClient.invalidateQueries());
const stale = apiError(409, "Mia changed TC-1.", [], "stale_version");
const GONE = apiError(404, "Test case not found.", [], "case_not_found");
const button = (name: string | RegExp) => screen.findByRole("button", { name });
/** By keyboard: here all clicks are at the same place, so the next one would look like a double click. */
const press = async (user: UserEvent, name: string) => {
  const found = await button(name);
  act(() => found.focus());
  await user.keyboard("{Enter}");
};
const sent = (calls: { call: string; body: unknown }[]) =>
  calls.filter(({ call }) => call.startsWith("POST"));
const comment = () => screen.findByRole<HTMLTextAreaElement>("textbox", { name: "Comment" });
const heading = (name: string | RegExp) => screen.findByRole("heading", { name });

// The queue

test("AC7: the queue shows who waits since when, and the menu how many", async () => {
  vi.spyOn(Date, "now").mockReturnValue(Date.parse("2026-12-29T13:00:00Z"));
  fakeApi({
    ...api(),
    [QUEUE]: queue({ ...waiting("TC-1"), approved_version: 1 }, waiting("TC-5")),
  });
  const { container } = openApp("/p/web/reviews", LEO);
  const rows = (await screen.findAllByRole("row")).slice(1);
  expect(rows).toHaveLength(2);
  expect(within(rows[0] as HTMLElement).getByRole("link", { name: "Title of TC-1" })).toHaveAttribute(
    "href",
    "/p/web/reviews/TC-1",
  );
  expect(rows[0]).toHaveTextContent("Version 1");
  expect(rows[0]).toHaveTextContent("Mia");
  expect(rows[0]).toHaveTextContent("2 hours ago");
  expect(rows[1]).toHaveTextContent("Never");
  expect(screen.getByRole("link", { name: "Reviews, 2 waiting" })).toBeVisible();
  await expectAccessible(container);
});

test("an empty queue says so, and the menu shows no number", async () => {
  fakeApi({ ...api(), [QUEUE]: queue(), [COUNT]: queue() });
  openApp("/p/web/reviews", LEO);
  expect(await heading("Nothing is waiting for review")).toBeVisible();
  expect(screen.getByRole("link", { name: "Reviews" })).toBeVisible();
});

test("the queue shows that it loads, and a failure can be retried", async () => {
  const { handlers } = fakeApi({ ...api(), [QUEUE]: "never" });
  const first = openApp("/p/web/reviews", LEO);
  expect(await screen.findByText("Loading the review queue")).toBeVisible();
  first.unmount();
  handlers[QUEUE] = apiError(400, "It did not work.");
  const { user } = openApp("/p/web/reviews", LEO);
  expect(await screen.findByText("It did not work.")).toBeVisible();
  handlers[QUEUE] = queue(waiting("TC-1"));
  await user.click(await button("Try again"));
  expect(await screen.findByRole("link", { name: "Title of TC-1" })).toBeVisible();
});

// The page of a case

test("AC1: a case is submitted with a comment for the version on screen", async () => {
  const { calls, handlers } = fakeApi({
    ...api("qa_engineer", { ...CASE, review: NOT_REVIEWED }),
    [`GET ${ONE}/reviews`]: { body: [] },
    [`POST ${ONE}/submit-review`]: () => {
      handlers[`GET ${ONE}`] = { body: CASE };
      handlers[`GET ${ONE}/reviews`] = { body: [made("submitted", "New payment flow")] };
      return { body: CASE };
    },
  });
  const { user, container } = openApp("/p/web/cases/TC-1", MIA);
  expect(await screen.findByText("Not reviewed")).toBeVisible();
  await press(user, "Submit for review");
  const dialog = await screen.findByRole("dialog", { name: "Submit TC-1 for review" });
  await expectAccessible(container);
  await user.type(within(dialog).getByLabelText("Comment (optional)"), "New payment flow");
  await user.click(within(dialog).getByRole("button", { name: "Submit for review" }));
  expect(await screen.findByText("Waiting for review")).toBeVisible();
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(sent(calls)).toEqual([
    expect.objectContaining({
      body: { version: 2, comment: "New payment flow", case_created_at: AT },
    }),
  ]);
  expect(await screen.findByText("New payment flow")).toBeVisible();
  expect(screen.getByRole("link", { name: "Open the review" })).toHaveAttribute(
    "href",
    "/p/web/reviews/TC-1",
  );
});

test("a failed submission stays in the dialog with its text", async () => {
  fakeApi({
    ...api("qa_engineer", { ...CASE, review: NOT_REVIEWED }),
    [`POST ${ONE}/submit-review`]: stale,
  });
  const { user } = openApp("/p/web/cases/TC-1", MIA);
  await press(user, "Submit for review");
  const dialog = await screen.findByRole("dialog");
  await user.type(within(dialog).getByLabelText("Comment (optional)"), "Please look");
  await user.click(within(dialog).getByRole("button", { name: "Submit for review" }));
  expect(await within(dialog).findByText("Mia changed TC-1.")).toBeVisible();
  expect(within(dialog).getByLabelText("Comment (optional)")).toHaveValue("Please look");
});

test("AC9: a waiting case is withdrawn with one request", async () => {
  const { calls, handlers } = fakeApi({
    ...api("qa_engineer"),
    [`POST ${ONE}/withdraw-review`]: () => {
      handlers[`GET ${ONE}`] = { body: { ...CASE, review: NOT_REVIEWED } };
      return { body: { ...CASE, review: NOT_REVIEWED } };
    },
  });
  const { user } = openApp("/p/web/cases/TC-1", MIA);
  await user.dblClick(await button("Withdraw"));
  expect(await button("Submit for review")).toBeVisible();
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(sent(calls)).toHaveLength(1);
});

test("AC3: the case shows what has to change, and can be submitted again", async () => {
  fakeApi({
    ...api("qa_engineer", { ...CASE, review: { ...NOT_REVIEWED, status: "changes_requested" } }),
    [`GET ${ONE}/reviews`]: { body: [made("changes_requested", "Say which card")] },
  });
  openApp("/p/web/cases/TC-1", MIA);
  const card = await screen.findByRole("region", { name: "Review" });
  expect(within(card).getByText("Changes requested")).toBeVisible();
  expect(await within(card).findByText("Say which card")).toBeVisible();
  expect(within(card).getByRole("button", { name: "Submit for review" })).toBeVisible();
});

test("AC4: a case edited after its approval says which version was approved", async () => {
  fakeApi({
    ...api("qa_engineer", { ...CASE, version: 3, review: { ...APPROVED, status: "none" } }),
    [`GET ${ONE}/reviews`]: { body: [made("approved")] },
  });
  const { container } = openApp("/p/web/cases/TC-1", MIA);
  expect(await screen.findByText("Not approved. Version 2 was approved.")).toBeVisible();
  const row = (await screen.findByRole("link", { name: "Version 2" })).closest("tr") as HTMLElement;
  await waitFor(() => expect(row).toHaveTextContent("By Leo Lead"));
  expect(within(row).getByRole("link", { name: "Compare with version 1" })).toHaveAttribute(
    "href",
    "/p/web/cases/TC-1/compare?from=1&to=2",
  );
  await expectAccessible(container);
});

test("AC12: an approval of one's own work says so", async () => {
  fakeApi(api("viewer", { ...CASE, review: { ...APPROVED, approved_by_author: true } }));
  openApp("/p/web/cases/TC-1", MIA);
  expect(await screen.findByText("Approved, version 2, by Leo Lead")).toBeVisible();
  expect(screen.getByText(/Approved by its author/)).toBeVisible();
});

test("AC8, AC10: an engineer comments on a case, and a viewer only reads", async () => {
  const { calls } = fakeApi({
    ...api("qa_engineer"),
    [`POST ${ONE}/reviews`]: { status: 201, body: made("commented", "Looks fine", 2, 2) },
  });
  const first = openApp("/p/web/cases/TC-1", MIA);
  await first.user.type(await comment(), "Looks fine");
  await press(first.user, "Add comment");
  expect(await screen.findByText("Your comment was added.")).toBeVisible();
  expect(await comment()).toHaveValue("");
  expect(sent(calls)[0]?.body).toEqual({
    decision: "comment",
    version: 2,
    comment: "Looks fine",
    case_created_at: AT,
  });
  first.unmount();

  fakeApi(api("viewer"));
  openApp("/p/web/cases/TC-1", MIA);
  expect(await screen.findByText("New payment flow")).toBeVisible();
  expect(screen.queryByRole("textbox", { name: "Comment" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Withdraw" })).not.toBeInTheDocument();
});

// The review

test("AC2, AC7: after an approval the next case is one step away", async () => {
  const { calls, handlers } = fakeApi({
    ...api(),
    [`POST ${ONE}/reviews`]: () => {
      handlers[`GET ${ONE}`] = { body: { ...CASE, review: APPROVED } };
      handlers[QUEUE] = queue(waiting("TC-5", "2026-12-29T11:30:00Z"));
      return { status: 201, body: made("approved", "", 2, 2) };
    },
  });
  const { user, container } = openApp("/p/web/reviews/TC-1", LEO);
  await expectAccessible(container);
  await press(user, "Approve version 2");
  const outcome = await heading("TC-1 is not waiting for review");
  await waitFor(() => expect(outcome).toHaveFocus());
  expect(screen.getByText("Approved, version 2, by Leo Lead")).toBeVisible();
  expect(screen.getByRole("link", { name: "Next: TC-5" })).toHaveAttribute(
    "href",
    "/p/web/reviews/TC-5",
  );
  expect(screen.queryByRole("button", { name: "Approve version 2" })).not.toBeInTheDocument();
  expect(sent(calls)).toHaveLength(1);
  expect(sent(calls)[0]?.body).toMatchObject({ decision: "approve", version: 2, comment: "" });
  await expectAccessible(container);
});

test("AC7: the next case is the one that waits after this one, not the first", async () => {
  fakeApi({
    ...api(),
    [QUEUE]: queue(waiting("TC-9", AT), waiting("TC-1"), waiting("TC-5", "2026-12-29T11:30:00Z")),
  });
  openApp("/p/web/reviews/TC-1", LEO);
  expect(await screen.findByRole("link", { name: "Next: TC-5" })).toBeVisible();
});

test("when nothing else waits, the last decision says so", async () => {
  const { handlers } = fakeApi({
    ...api(),
    [QUEUE]: queue(waiting("TC-1")),
    [`POST ${ONE}/reviews`]: () => {
      handlers[`GET ${ONE}`] = { body: { ...CASE, review: APPROVED } };
      handlers[QUEUE] = queue();
      return { status: 201, body: made("approved", "", 2, 2) };
    },
  });
  const { user } = openApp("/p/web/reviews/TC-1", LEO);
  await press(user, "Approve version 2");
  expect(await screen.findByText("Nothing else is waiting for review.")).toBeVisible();
});

test("AC3: asking for changes needs a comment", async () => {
  const { calls } = fakeApi({
    ...api(),
    [`POST ${ONE}/reviews`]: { status: 201, body: made("changes_requested", "Say which", 2, 2) },
  });
  const { user } = openApp("/p/web/reviews/TC-1", LEO);
  await press(user, "Ask for changes");
  await waitFor(async () => expect(await comment()).toBeInvalid());
  expect(sent(calls)).toEqual([]);
  await user.type(await comment(), "Say which");
  await press(user, "Ask for changes");
  await waitFor(() =>
    expect(sent(calls)[0]?.body).toMatchObject({ decision: "request_changes", comment: "Say which" }),
  );
});

test("AC5: approving an old version decides nothing and shows what changed", async () => {
  const { calls, handlers } = fakeApi({
    ...api(),
    [`POST ${ONE}/reviews`]: () => {
      const changed = api("qa_lead", { ...CASE, version: 3, title: "Pay with a stored card" });
      handlers[`GET ${ONE}`] = changed[`GET ${ONE}`] as { body: unknown };
      handlers[`GET ${ONE}/versions`] = changed[`GET ${ONE}/versions`] as { body: unknown };
      return stale;
    },
  });
  const { user, container } = openApp("/p/web/reviews/TC-1", LEO);
  await user.type(await comment(), "Fine by me");
  await press(user, "Approve version 2");
  const changed = await heading("Mia changed this test case after you opened it");
  expect(changed).toHaveFocus();
  const panel = changed.closest("section") as HTMLElement;
  expect(within(panel).getByText(/it is now at version 3\. Nothing was decided\./)).toBeVisible();
  expect(await within(panel).findByText("stored")).toBeVisible();
  expect(screen.queryByRole("button", { name: /^Approve/ })).not.toBeInTheDocument();
  await expectAccessible(container);

  await press(user, "Go on with version 3");
  expect(await comment()).toHaveValue("Fine by me");
  handlers[`POST ${ONE}/reviews`] = { status: 201, body: made("approved", "Fine by me", 3, 2) };
  await press(user, "Approve version 3");
  await waitFor(() => expect(sent(calls)[1]?.body).toMatchObject({ version: 3 }));
});

test("AC5: a change that arrives by itself does not swap the text under the reader", async () => {
  const { handlers } = fakeApi(api());
  const { queryClient } = openApp("/p/web/reviews/TC-1", LEO);
  expect(await button("Approve version 2")).toBeVisible();
  handlers[`GET ${ONE}`] = { body: { ...CASE, version: 3 } };
  await act(() => queryClient.invalidateQueries());
  expect(await button("Go on with version 3")).toBeVisible();
  expect(screen.queryByRole("button", { name: /^Approve/ })).not.toBeInTheDocument();
});

test("a new case with the key of a deleted one is not taken for the old one", async () => {
  const { calls, handlers } = fakeApi({
    ...api(),
    [`POST ${ONE}/reviews`]: { status: 201, body: made("approved", "", 2, 2) },
  });
  const { queryClient, user, container } = openApp("/p/web/reviews/TC-1", LEO);
  expect(await button("Approve version 2")).toBeVisible();
  await user.type(await comment(), "About the old one");
  const other = { created_at: LATER, steps: [step("Empty the bin")] };
  handlers[`GET ${ONE}`] = { body: { ...CASE, ...other } };
  await act(() => queryClient.invalidateQueries());
  expect(
    await heading("TC-1 was deleted after you opened it, and is now another test case"),
  ).toBeVisible();
  expect(screen.getByText(/now another test case\. Your comment was not sent/)).toBeVisible();
  expect(await comment()).toHaveValue("About the old one");
  // The versions answer with the old text all the time, as a cache would.
  await press(user, "Review the new test case");
  expect(await screen.findByText("Empty the bin")).toBeVisible();
  expect(screen.queryByText("Select Pay now")).not.toBeInTheDocument();
  // The text can be copied, but nothing sends it until its writer says so.
  expect(await comment()).toHaveValue("About the old one");
  expect(await comment()).toHaveAttribute("readonly");
  expect(screen.queryByRole("button", { name: /^Approve/ })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Add comment" })).not.toBeInTheDocument();
  await expectAccessible(container);
  await press(user, "Write about the new TC-1 instead");
  await user.clear(await comment());
  await press(user, "Approve version 2");
  await waitFor(() =>
    expect(sent(calls)[0]?.body).toMatchObject({
      decision: "approve",
      comment: "",
      case_created_at: LATER,
    }),
  );
});

test("AC6: the review marks what changed since the approved version with signs and words", async () => {
  fakeApi(api("qa_lead", { ...CASE, review: { ...WAITING, approved_version: 1, approved_by: "Leo" } }));
  openApp("/p/web/reviews/TC-1", LEO);
  expect(
    await screen.findByText(
      "From version 1 to version 2: the title changed, the preconditions changed, 1 step added.",
    ),
  ).toBeVisible();
  const title = screen.getByRole("region", { name: "Title" });
  expect(title.querySelector("ins")).toHaveTextContent("+ added: saved");
  expect(screen.getByRole("heading", { name: "Step 2 + Added" })).toBeVisible();
  expect(screen.getByRole("heading", { name: "Step 1" })).toBeVisible();
});

test("AC6: a case that was never approved is shown whole", async () => {
  fakeApi(api());
  openApp("/p/web/reviews/TC-1", LEO);
  expect(await screen.findByText(/No version was approved yet, so this is the whole/)).toBeVisible();
  expect(await screen.findByText("Select Pay now")).toBeVisible();
  expect(document.querySelector("ins, del")).toBeNull();
});

test("AC10: an engineer can comment on a waiting case but not decide", async () => {
  fakeApi(api("qa_engineer"));
  openApp("/p/web/reviews/TC-1", MIA);
  expect(await button("Add comment")).toBeVisible();
  expect(screen.queryByRole("button", { name: /Approve|Ask for changes/ })).not.toBeInTheDocument();
});

test("a lead who lost the role reads it where they are, and keeps the text", async () => {
  const { handlers } = fakeApi({
    ...api(),
    [`POST ${ONE}/reviews`]: () => {
      handlers["GET /api/v1/projects"] = api("viewer")["GET /api/v1/projects"] as { body: unknown };
      return apiError(403, "Your role does not allow this.", [], "forbidden");
    },
  });
  const { user } = openApp("/p/web/reviews/TC-1", LEO);
  await user.type(await comment(), "Fine by me");
  await press(user, "Approve version 2");
  const message = await screen.findByText(/Nothing was saved\. Your role/);
  expect(message.parentElement).toHaveFocus();
  expect(await comment()).toHaveValue("Fine by me");
});

test("a typed comment is not lost by leaving without a question", async () => {
  fakeApi(api());
  const { user } = openApp("/p/web/reviews/TC-1", LEO);
  await user.type(await comment(), "Half a thought");
  await user.click(await screen.findByRole("link", { name: "Next: TC-5" }));
  expect(await screen.findByRole("dialog", { name: "Leave without sending?" })).toBeVisible();
});

test("the review of a case that does not exist says so", async () => {
  fakeApi({
    ...api(),
    [`GET ${ONE}`]: GONE,
  });
  openApp("/p/web/reviews/TC-1", LEO);
  expect(await heading("Test case not found")).toBeVisible();
});

test("an archived case cannot be reviewed", async () => {
  fakeApi(api("qa_lead", { ...CASE, is_archived: true }));
  openApp("/p/web/reviews/TC-1", LEO);
  expect(await heading("TC-1 is archived, so nobody can review it")).toBeVisible();
  expect(screen.queryByRole("button", { name: /Approve|comment/ })).not.toBeInTheDocument();
});

// Comparing

test("AC6: any two versions are compared, and the address keeps the choice", async () => {
  fakeApi(api("viewer", { ...CASE, version: 3 }));
  const { user, router, container } = openApp("/p/web/cases/TC-1/compare", MIA);
  // The last two, when the address does not say which.
  expect(await screen.findByText("From version 2 to version 3: the title changed.")).toBeVisible();
  await user.selectOptions(screen.getByLabelText("From"), "1");
  expect(await screen.findByText(/^From version 1 to version 3: /)).toBeVisible();
  expect(router.state.location.search).toBe("?from=1&to=3");
  await user.selectOptions(screen.getByLabelText("To"), "1");
  expect(await screen.findByText("These versions are the same")).toBeVisible();
  await expectAccessible(container);
});

test("comparing with a version that does not exist says so", async () => {
  fakeApi(api("viewer"));
  openApp("/p/web/cases/TC-1/compare?from=1&to=9", MIA);
  expect(await heading("Version not found")).toBeVisible();
  expect(screen.getByText("TC-1 has versions 1 to 2.")).toBeVisible();
});

// Text that was typed, and what is on screen

test.each(["/p/web/reviews/TC-1", "/p/web/cases/TC-1"])(
  "a comment stays to copy when someone archives the case (%s)",
  async (path) => {
    const { handlers } = fakeApi(api());
    const { queryClient, user, container } = openApp(path, LEO);
    await user.type(await comment(), "Half a thought");
    handlers[`GET ${ONE}`] = { body: { ...CASE, is_archived: true } };
    await reload(queryClient);
    expect(
      await screen.findByText(
        "TC-1 is archived. Your comment was not sent. It stays here for you to copy.",
      ),
    ).toBeVisible();
    expect(await comment()).toHaveValue("Half a thought");
    expect(await comment()).toHaveAttribute("readonly");
    expect(screen.queryByRole("button", { name: "Add comment" })).not.toBeInTheDocument();
    await expectAccessible(container);
    // Restored, it can be sent after all.
    handlers[`GET ${ONE}`] = { body: CASE };
    await reload(queryClient);
    expect(await button("Add comment")).toBeVisible();
    expect(await comment()).toHaveValue("Half a thought");
  },
);

test("archiving the case oneself keeps the comment", async () => {
  const archived = { ...CASE, is_archived: true };
  const { handlers } = fakeApi({
    ...api("qa_engineer"),
    [`POST ${ONE}/archive`]: () => {
      handlers[`GET ${ONE}`] = { body: archived };
      return { body: archived };
    },
  });
  const { user } = openApp("/p/web/cases/TC-1", MIA);
  await user.type(await comment(), "Half a thought");
  await press(user, "Archive");
  expect(await screen.findByText(/^TC-1 is archived\. Your comment was not sent/)).toBeVisible();
  expect(await comment()).toHaveValue("Half a thought");
});

test("a comment stays when the case is deleted during the review", async () => {
  const { handlers } = fakeApi(api("qa_lead", { ...CASE, review: NOT_REVIEWED }));
  const { queryClient, user } = openApp("/p/web/reviews/TC-1", LEO);
  await user.type(await comment(), "Half a thought");
  handlers[`GET ${ONE}`] = GONE;
  await reload(queryClient);
  expect(await heading("TC-1 was deleted")).toBeVisible();
  expect(await comment()).toHaveValue("Half a thought");
});

test("what is typed while a comment is on its way stays", async () => {
  const slow = later({ status: 201, body: made("commented", "One", 2, 2) });
  const { calls } = fakeApi({ ...api("qa_engineer"), [`POST ${ONE}/reviews`]: slow.handler });
  const { user } = openApp("/p/web/cases/TC-1", MIA);
  await user.type(await comment(), "One");
  await press(user, "Add comment");
  await user.type(await comment(), " and two");
  // It does nothing while the first one is on its way.
  await press(user, "Add comment");
  await slow.arrive();
  expect(await screen.findByText("Saved. What you typed after that was not sent.")).toBeVisible();
  expect(await comment()).toHaveValue("One and two");
  expect(sent(calls)).toEqual([
    expect.objectContaining({ body: expect.objectContaining({ comment: "One" }) as unknown }),
  ]);
});

test("an outdated submission goes on with the new version once the user says so", async () => {
  const free = { ...CASE, review: NOT_REVIEWED };
  const { calls, handlers } = fakeApi({
    ...api("qa_engineer", free),
    [`POST ${ONE}/submit-review`]: () => {
      handlers[`GET ${ONE}`] = { body: { ...free, version: 3 } };
      return stale;
    },
  });
  const { user, container } = openApp("/p/web/cases/TC-1", MIA);
  await press(user, "Submit for review");
  const dialog = await screen.findByRole("dialog");
  await user.type(within(dialog).getByLabelText("Comment (optional)"), "Please look");
  await user.click(within(dialog).getByRole("button", { name: "Submit for review" }));
  expect(await within(dialog).findByText(/It is now at version 3, and you have seen version 2/)).toBeVisible();
  expect(within(dialog).getByRole("link", { name: /See what changed/ })).toHaveAttribute(
    "href",
    "/p/web/cases/TC-1/compare?from=2&to=3",
  );
  expect(within(dialog).queryByRole("button", { name: "Submit for review" })).toBeNull();
  await expectAccessible(container);
  const saved = { ...free, version: 3, review: WAITING };
  handlers[`POST ${ONE}/submit-review`] = { body: saved };
  // Submitting is another click, and not the second one of a double click.
  await user.dblClick(within(dialog).getByRole("button", { name: "Go on with version 3" }));
  expect(sent(calls)).toHaveLength(1);
  expect(within(dialog).getByText(/^Version 3 waits in the review queue/)).toBeVisible();
  expect(within(dialog).getByLabelText("Comment (optional)")).toHaveValue("Please look");
  act(() => within(dialog).getByRole("button", { name: "Submit for review" }).focus());
  await user.keyboard("{Enter}");
  await waitFor(() =>
    expect(sent(calls)[1]?.body).toEqual({
      version: 3,
      comment: "Please look",
      case_created_at: AT,
    }),
  );
});

test("cancelling a submission keeps its comment for the next try", async () => {
  fakeApi(api("qa_engineer", { ...CASE, review: NOT_REVIEWED }));
  const { user } = openApp("/p/web/cases/TC-1", MIA);
  await press(user, "Submit for review");
  await user.type(await screen.findByLabelText("Comment (optional)"), "Please look");
  await press(user, "Cancel");
  await press(user, "Submit for review");
  expect(await screen.findByLabelText("Comment (optional)")).toHaveValue("Please look");
});

test("the comment of a cancelled submission does not go to a new case with the same key", async () => {
  const free = { ...CASE, review: NOT_REVIEWED };
  const { handlers } = fakeApi(api("qa_engineer", free));
  const { queryClient, user } = openApp("/p/web/cases/TC-1", MIA);
  await press(user, "Submit for review");
  await user.type(await screen.findByLabelText("Comment (optional)"), "Please look");
  await press(user, "Cancel");
  handlers[`GET ${ONE}`] = { body: { ...free, created_at: LATER } };
  await reload(queryClient);
  await press(user, "Submit for review");
  expect(await screen.findByLabelText("Comment (optional)")).toHaveValue("");
});

test("an open submission does not take its comment to a new case with the same key", async () => {
  const free = { ...CASE, review: NOT_REVIEWED };
  const { handlers } = fakeApi(api("qa_engineer", free));
  const { queryClient, user } = openApp("/p/web/cases/TC-1", MIA);
  await press(user, "Submit for review");
  await user.type(await screen.findByLabelText("Comment (optional)"), "Please look");
  handlers[`GET ${ONE}`] = { body: { ...free, created_at: LATER } };
  await reload(queryClient);
  expect(await screen.findByText(/Copy your comment if you need it/)).toBeVisible();
  expect(screen.getByLabelText("Comment (optional)")).toHaveValue("Please look");
  await press(user, "Go on with version 2");
  expect(screen.getByLabelText("Comment (optional)")).toHaveValue("");
});

test("the base of a comparison is never the text of a deleted case", async () => {
  const review = { ...WAITING, approved_version: 1, approved_by: "Leo" };
  const { handlers } = fakeApi(api("qa_lead", { ...CASE, review }));
  const { queryClient, user } = openApp("/p/web/reviews/TC-1", LEO);
  await waitFor(async () => expect(await button("Approve version 2")).toBeEnabled());
  const slow = later({
    body: { ...VERSIONS[1], title: "Empty the bin", created_by: "Mia", created_at: LATER },
  });
  handlers[`GET ${ONE}`] = { body: { ...CASE, review, created_at: LATER } };
  handlers[`GET ${ONE}/versions/1`] = slow.handler;
  void act(() => void queryClient.invalidateQueries());
  await press(user, "Review the new test case");
  expect(await screen.findByText("Comparing versions")).toBeVisible();
  expect(await button("Approve version 2")).toBeDisabled();
  await slow.arrive();
  await waitFor(async () => expect(await button("Approve version 2")).toBeEnabled());
  expect(screen.getByText("Empty the bin")).toBeVisible();
});

test("a change of nothing but spaces can be seen", async () => {
  const fakes = api("viewer");
  const version = (preconditions: string, data: string) => ({
    body: {
      ...VERSIONS[2],
      preconditions,
      steps: [{ ...step("Open the cart"), data }],
      created_by: "Mia",
      created_at: AT,
    },
  });
  fakeApi({
    ...fakes,
    [`GET ${ONE}/versions/1`]: version("", ""),
    [`GET ${ONE}/versions/2`]: version("\n", " "),
  });
  const { container } = openApp("/p/web/cases/TC-1/compare?from=1&to=2", MIA);
  expect(await screen.findByText("Test data")).toBeVisible();
  const marks = [...container.querySelectorAll(".case-section ins")];
  expect(marks.map((mark) => mark.textContent)).toEqual([
    "+ added: ↵\nonly spaces or line breaks, end. ",
    "+ added: ␣only spaces or line breaks, end. ",
  ]);
  expect(screen.queryByText("No preconditions")).not.toBeInTheDocument();
  expect(screen.queryByText("Expected result")).not.toBeInTheDocument();
  await expectAccessible(container);
});

test.each(["", "Half a thought"])(
  "after an edit, a comment on a case that is not waiting can go to the new version (%j)",
  async (typed) => {
    const free = { ...CASE, review: NOT_REVIEWED };
    const { calls, handlers } = fakeApi({
      ...api("qa_lead", free),
      [`POST ${ONE}/reviews`]: { status: 201, body: made("commented", "Typo", 3, 2) },
    });
    const { queryClient, user, container } = openApp("/p/web/reviews/TC-1", LEO);
    if (typed) await user.type(await comment(), typed);
    expect(await screen.findByText(/^About version 2\./)).toBeVisible();
    handlers[`GET ${ONE}`] = { body: { ...free, version: 3 } };
    await reload(queryClient);
    expect(await screen.findByText(/It is now at version 3, and your comment is about version 2/)).toBeVisible();
    await expectAccessible(container);
    await press(user, "Write about version 3 instead");
    // The focus is on what happened, so a second Enter changes nothing.
    expect(document.activeElement).toHaveTextContent("You now write about version 3.");
    await user.keyboard("{Enter}");
    expect(await comment()).toHaveValue(typed);
    expect(sent(calls)).toHaveLength(0);
    expect(screen.queryByRole("button", { name: /^Write about/ })).not.toBeInTheDocument();
    await user.type(await comment(), "Typo");
    await press(user, "Add comment");
    await waitFor(() =>
      expect(sent(calls)[0]?.body).toMatchObject({ version: 3, comment: `${typed}Typo` }),
    );
  },
);

test("the page of a case that was deleted says so and keeps the comment", async () => {
  const { handlers } = fakeApi({
    ...api("qa_lead", fresh()),
    [`POST ${ONE}/reviews`]: () => {
      handlers[`GET ${ONE}`] = GONE;
      return GONE;
    },
  });
  const { user, container } = openApp("/p/web/cases/TC-1", LEO);
  await user.type(await comment(), "Half a thought");
  await press(user, "Add comment");
  expect(await heading("TC-1 was deleted")).toBeVisible();
  expect(await comment()).toHaveValue("Half a thought");
  expect(await comment()).toHaveAttribute("readonly");
  expect(
    screen.getByText("TC-1 was deleted. Your comment was not sent. It stays here for you to copy."),
  ).toBeVisible();
  expect(screen.queryByText("Test case not found.")).not.toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Edit" })).not.toBeInTheDocument();
  for (const name of ["Archive", "Delete", "Submit for review", "Add comment"]) {
    expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
  }
  await waitFor(() => expect(screen.getByRole("heading", { name: "TC-1 was deleted" })).toHaveFocus());
  await expectAccessible(container);
});

test("submitting a case that was deleted keeps the comment to copy", async () => {
  const { handlers } = fakeApi({
    ...api("qa_engineer", fresh()),
    [`POST ${ONE}/submit-review`]: () => {
      handlers[`GET ${ONE}`] = GONE;
      return GONE;
    },
  });
  const { user } = openApp("/p/web/cases/TC-1", MIA);
  await press(user, "Submit for review");
  const dialog = await screen.findByRole("dialog");
  await user.type(within(dialog).getByLabelText("Comment (optional)"), "Please look");
  act(() => within(dialog).getByRole("button", { name: "Submit for review" }).focus());
  await user.keyboard("{Enter}");
  expect(await within(dialog).findByText(/Nothing was submitted\. Your comment stays here/)).toBeVisible();
  expect(within(dialog).getByLabelText("Comment (optional)")).toHaveValue("Please look");
  expect(within(dialog).queryByRole("button", { name: "Submit for review" })).toBeNull();
  await press(user, "Close");
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(await heading("TC-1 was deleted")).toBeVisible();
});

test("why a comment was refused goes away when the case is restored", async () => {
  const { handlers } = fakeApi({
    ...api("qa_engineer"),
    [`POST ${ONE}/reviews`]: () => {
      handlers[`GET ${ONE}`] = { body: { ...CASE, is_archived: true } };
      return apiError(409, "TC-1 is archived. Restore it first.");
    },
  });
  const { queryClient, user } = openApp("/p/web/cases/TC-1", MIA);
  await user.type(await comment(), "Half a thought");
  await press(user, "Add comment");
  expect(await screen.findByText(/^TC-1 is archived\. Your comment was not sent/)).toBeVisible();
  handlers[`GET ${ONE}`] = { body: CASE };
  await reload(queryClient);
  expect(await button("Add comment")).toBeVisible();
  await waitFor(() =>
    expect(screen.queryByText("TC-1 is archived. Restore it first.")).not.toBeInTheDocument(),
  );
  expect(await comment()).toHaveValue("Half a thought");
});

test("nobody decides before the changes are on screen, or when they cannot be loaded", async () => {
  const before = later({ body: { ...VERSIONS[1], created_by: "Mia", created_at: AT } });
  const item = { ...CASE, review: { ...WAITING, approved_version: 1, approved_by: "Leo" } };
  const { handlers } = fakeApi({ ...api("qa_lead", item), [`GET ${ONE}/versions/1`]: before.handler });
  const first = openApp("/p/web/reviews/TC-1", LEO);
  expect(await button("Approve version 2")).toBeDisabled();
  expect(await button("Ask for changes")).toBeDisabled();
  expect(await button("Add comment")).toBeEnabled();
  expect(screen.getByText("You can decide as soon as the changes are on screen.")).toBeVisible();
  await before.arrive();
  await waitFor(async () => expect(await button("Approve version 2")).toBeEnabled());
  first.unmount();

  handlers[`GET ${ONE}/versions/1`] = apiError(400, "It did not work.");
  const { user } = openApp("/p/web/reviews/TC-1", LEO);
  expect(await screen.findByText("It did not work.")).toBeVisible();
  expect(await button("Approve version 2")).toBeDisabled();
  expect(screen.getByText(/^What changed could not be loaded\./)).toBeVisible();
  handlers[`GET ${ONE}/versions/1`] = { body: { ...VERSIONS[1], created_by: "Mia", created_at: AT } };
  await user.click(await button("Try again"));
  await waitFor(async () => expect(await button("Ask for changes")).toBeEnabled());
});

test("a comment is about the version its writer had on screen", async () => {
  const { calls, handlers } = fakeApi({
    ...api("qa_engineer"),
    [`POST ${ONE}/reviews`]: { status: 201, body: made("commented", "Typo in step 1", 2, 2) },
  });
  const { queryClient, user, container } = openApp("/p/web/cases/TC-1", MIA);
  await user.type(await comment(), "Typo in step 1");
  handlers[`GET ${ONE}`] = { body: { ...CASE, version: 3 } };
  await reload(queryClient);
  expect(await screen.findByText(/Your comment is about version 2, as you read it\./)).toBeVisible();
  expect(await button("Write about version 3 instead")).toBeVisible();
  await expectAccessible(container);
  await press(user, "Add comment");
  await waitFor(() => expect(sent(calls)[0]?.body).toMatchObject({ version: 2 }));
  expect(await screen.findByText("Your comment was added.")).toBeVisible();
  // The next one is about what is there now.
  expect(await screen.findByText(/^About version 3\./)).toBeVisible();
});

test("a comment can be moved to the new version", async () => {
  const { calls, handlers } = fakeApi({
    ...api("qa_engineer"),
    [`POST ${ONE}/reviews`]: { status: 201, body: made("commented", "Typo", 3, 2) },
  });
  const { queryClient, user } = openApp("/p/web/cases/TC-1", MIA);
  await user.type(await comment(), "Typo");
  handlers[`GET ${ONE}`] = { body: { ...CASE, version: 3 } };
  await reload(queryClient);
  await press(user, "Write about version 3 instead");
  await press(user, "Add comment");
  await waitFor(() => expect(sent(calls)[0]?.body).toMatchObject({ version: 3, comment: "Typo" }));
});

test("an empty second comment does not say that it was added", async () => {
  fakeApi({
    ...api("qa_engineer"),
    [`POST ${ONE}/reviews`]: { status: 201, body: made("commented", "One", 2, 2) },
  });
  const { user } = openApp("/p/web/cases/TC-1", MIA);
  await user.type(await comment(), "One");
  await press(user, "Add comment");
  expect(await screen.findByText("Your comment was added.")).toBeVisible();
  await press(user, "Add comment");
  expect(await screen.findByText("Fill in this field.")).toBeVisible();
  expect(screen.queryByText("Your comment was added.")).not.toBeInTheDocument();
});

// Deleting

const fresh = (review: object = NOT_REVIEWED) => ({ ...CASE, version: 1, review });

test("a case with a review history offers no delete", async () => {
  fakeApi(api("qa_lead", fresh({ ...NOT_REVIEWED, has_history: true })));
  openApp("/p/web/cases/TC-1", LEO);
  expect(await button("Archive")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();
});

test("a comment takes the delete button away at once", async () => {
  const { handlers } = fakeApi({
    ...api("qa_lead", fresh()),
    [`POST ${ONE}/reviews`]: () => {
      handlers[`GET ${ONE}`] = "never";
      return { status: 201, body: made("commented", "Hm", 1, 2) };
    },
  });
  const { user } = openApp("/p/web/cases/TC-1", LEO);
  expect(await button("Delete")).toBeVisible();
  await user.type(await comment(), "Hm");
  await press(user, "Add comment");
  expect(await screen.findByText("Your comment was added.")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();
});

test("a delete that a review came before says why it was refused", async () => {
  const why = "TC-1 has a review history, which is never deleted. Archive it instead.";
  fakeApi({ ...api("qa_lead", fresh()), [`DELETE ${ONE}`]: apiError(409, why, [], "conflict") });
  const { user } = openApp("/p/web/cases/TC-1", LEO);
  await press(user, "Delete");
  await press(user, "Delete test case");
  expect(await within(screen.getByRole("dialog")).findByText(why)).toBeVisible();
});

test("deleting a case with a half-typed comment leaves its page", async () => {
  fakeApi({
    ...api("qa_lead", fresh()),
    [`DELETE ${ONE}`]: { status: 204 },
    [`GET ${P}/test-cases/search?archived=false&limit=50`]: queue(),
  });
  const { user, router } = openApp("/p/web/cases/TC-1", LEO);
  await user.type(await comment(), "Half a thought");
  await press(user, "Delete");
  expect(screen.getByText(/The comment you have typed is lost too\./)).toBeVisible();
  await press(user, "Delete test case");
  await waitFor(() => expect(router.state.location.pathname).toBe("/p/web/cases"));
  expect(await screen.findByText("TC-1 was deleted.")).toBeVisible();
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

// The number in the menu

test("archiving and restoring a waiting case changes the number in the menu", async () => {
  const { handlers } = fakeApi(api("qa_engineer"));
  for (const [action, is_archived] of [["archive", true], ["restore", false]] as const) {
    handlers[`POST ${ONE}/${action}`] = () => {
      const body = { ...CASE, is_archived };
      handlers[`GET ${ONE}`] = { body };
      handlers[COUNT] = { body: { items: [], total: is_archived ? 1 : 2, next_cursor: null } };
      return { body };
    };
  }
  const { user } = openApp("/p/web/cases/TC-1", MIA);
  expect(await screen.findByRole("link", { name: "Reviews, 2 waiting" })).toBeVisible();
  await press(user, "Archive");
  expect(await screen.findByRole("link", { name: "Reviews, 1 waiting" })).toBeVisible();
  await press(user, "Restore");
  expect(await screen.findByRole("link", { name: "Reviews, 2 waiting" })).toBeVisible();
});

test("the menu asks only for the number, and more pages are not loaded again by themselves", async () => {
  const more = `${QUEUE}&cursor=next`;
  const { calls } = fakeApi({
    ...api(),
    [QUEUE]: { body: { items: [waiting("TC-1")], total: 2, next_cursor: "next" } },
    [more]: queue(waiting("TC-5")),
  });
  const first = openApp("/p/web/cases/TC-1", LEO);
  await screen.findByRole("link", { name: "Reviews, 2 waiting" });
  expect(calls.map(({ call }) => call)).not.toContain(QUEUE);
  first.unmount();

  const { user } = openApp("/p/web/reviews", LEO);
  await press(user, "Load more");
  await screen.findByRole("link", { name: "Title of TC-5" });
  const before = calls.length;
  // Long enough for everything to count as old, and then the window gets the focus.
  vi.spyOn(Date, "now").mockReturnValue(Date.now() + 60_000);
  act(() => void window.dispatchEvent(new Event("visibilitychange")));
  await waitFor(() => expect(calls.slice(before).map(({ call }) => call)).toContain(COUNT));
  const again = calls.slice(before).map(({ call }) => call);
  expect(again).not.toContain(QUEUE);
  expect(again).not.toContain(more);
});

test.each([
  ["changes_requested", "changes_requested", /^Leo Lead asked for changes, /],
  ["none", "withdrawn", /^Leo Lead took it back from the review, /],
])("a review that is over says who ended it (%s)", async (status, action, text) => {
  fakeApi({
    ...api("qa_lead", { ...CASE, review: { ...NOT_REVIEWED, status } }),
    [`GET ${ONE}/reviews`]: { body: [made("commented", "Later", 2, 3), made(action, "Because", 2, 2)] },
  });
  openApp("/p/web/reviews/TC-1", LEO);
  const outcome = await screen.findByRole("region", { name: "TC-1 is not waiting for review" });
  expect(await within(outcome).findByText(text)).toBeVisible();
});

// What others do

test("the menu always shows the number of the queue that was loaded", async () => {
  const slow = later({ body: { items: [], total: 2, next_cursor: null } });
  fakeApi({
    ...api(),
    [COUNT]: slow.handler,
    [QUEUE]: queue(waiting("TC-1"), waiting("TC-5"), waiting("TC-6")),
  });
  openApp("/p/web/reviews", LEO);
  expect(await screen.findByText("Showing 3 of 3")).toBeVisible();
  expect(await screen.findByRole("link", { name: "Reviews, 3 waiting" })).toBeVisible();
  // An older answer that comes later does not count.
  await slow.arrive();
  expect(screen.getByRole("link", { name: "Reviews, 3 waiting" })).toBeVisible();
});

test("the number is asked again on another page and on return to the tab, and never by itself", async () => {
  const { calls, handlers } = fakeApi(api());
  const { user } = openApp("/p/web/cases/TC-1", LEO);
  await screen.findByRole("link", { name: "Reviews, 2 waiting" });
  const asked = () => calls.filter(({ call }) => call === COUNT).length;
  const count = (total: number) => {
    handlers[COUNT] = { body: { items: [], total, next_cursor: null } };
  };
  expect(asked()).toBe(1);

  count(3);
  await user.click(screen.getByRole("link", { name: "Members" }));
  expect(await screen.findByRole("link", { name: "Reviews, 3 waiting" })).toBeVisible();
  expect(asked()).toBe(2);

  // A browser may send both, and one request is enough.
  count(4);
  act(() => {
    document.dispatchEvent(new Event("visibilitychange", { bubbles: true }));
    window.dispatchEvent(new Event("focus"));
  });
  expect(await screen.findByRole("link", { name: "Reviews, 4 waiting" })).toBeVisible();
  expect(asked()).toBe(3);

  // Leaving the tab asks nothing.
  const state = vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
  act(() => void document.dispatchEvent(new Event("visibilitychange", { bubbles: true })));
  state.mockRestore();
  expect(asked()).toBe(3);
});

test("returning to an open queue loads it, and the number with it", async () => {
  const { handlers } = fakeApi(api());
  openApp("/p/web/reviews", LEO);
  expect(await screen.findByText("Showing 2 of 2")).toBeVisible();
  handlers[QUEUE] = queue(waiting("TC-1"), waiting("TC-5"), waiting("TC-6"));
  act(() => void window.dispatchEvent(new Event("focus")));
  expect(await screen.findByText("Showing 3 of 3")).toBeVisible();
  expect(screen.getByRole("link", { name: "Reviews, 3 waiting" })).toBeVisible();
});

test("opening the queue always asks again and shows the old list meanwhile", async () => {
  const { handlers } = fakeApi(api());
  const { user } = openApp("/p/web/reviews", LEO);
  await screen.findByRole("link", { name: "Title of TC-1" });
  await user.click(screen.getByRole("link", { name: "Members" }));
  const slow = later(queue(waiting("TC-7")));
  handlers[QUEUE] = slow.handler;
  await user.click(await screen.findByRole("link", { name: /^Reviews/ }));
  expect(await screen.findByRole("link", { name: "Title of TC-1" })).toBeVisible();
  await slow.arrive();
  expect(await screen.findByRole("link", { name: "Title of TC-7" })).toBeVisible();
  expect(screen.queryByRole("link", { name: "Title of TC-1" })).not.toBeInTheDocument();
  // Also when it is open already.
  handlers[QUEUE] = queue(waiting("TC-8"));
  await user.click(screen.getByRole("link", { name: /^Reviews/ }));
  expect(await screen.findByRole("link", { name: "Title of TC-8" })).toBeVisible();
});

test("the queue stays a table for screen readers when a phone shows it as blocks", async () => {
  fakeApi(api());
  openApp("/p/web/reviews", LEO);
  const names = (await screen.findAllByRole("columnheader")).map((cell) => cell.textContent);
  const cells = within(screen.getAllByRole("row")[1] as HTMLElement).getAllByRole("cell");
  expect(cells.map((cell) => cell.dataset.label)).toEqual(names);
  // CSS takes away the meaning that the elements have by themselves.
  for (const element of [screen.getByRole("table"), ...screen.getAllByRole("row"), ...cells]) {
    expect(element).toHaveAttribute("role");
  }
});

// After an action

test("the submit dialog opens with the focus in the comment", async () => {
  const free = { ...CASE, review: NOT_REVIEWED };
  fakeApi(api("qa_engineer", free));
  const { user } = openApp("/p/web/cases/TC-1", MIA);
  await press(user, "Submit for review");
  expect(await screen.findByLabelText("Comment (optional)")).toHaveFocus();
});

test("pressing Enter twice on going on with a new version submits nothing", async () => {
  const free = { ...CASE, review: NOT_REVIEWED };
  const { calls, handlers } = fakeApi(api("qa_engineer", free));
  const { queryClient, user } = openApp("/p/web/cases/TC-1", MIA);
  await press(user, "Submit for review");
  handlers[`GET ${ONE}`] = { body: { ...free, version: 3 } };
  await reload(queryClient);
  await press(user, "Go on with version 3");
  expect(document.activeElement).toHaveTextContent(/^Version 3 waits in the review queue/);
  await user.keyboard("{Enter}");
  expect(sent(calls)).toHaveLength(0);
});

test("pressing Enter twice submits, or takes back, and not both", async () => {
  const free = { ...CASE, review: NOT_REVIEWED };
  const { calls, handlers } = fakeApi({
    ...api("qa_engineer", free),
    [`POST ${ONE}/submit-review`]: () => ({ body: (handlers[`GET ${ONE}`] = { body: CASE }).body }),
    [`POST ${ONE}/withdraw-review`]: () => ({ body: (handlers[`GET ${ONE}`] = { body: free }).body }),
  });
  const { user } = openApp("/p/web/cases/TC-1", MIA);
  await press(user, "Submit for review");
  const dialog = await screen.findByRole("dialog");
  act(() => within(dialog).getByRole("button", { name: "Submit for review" }).focus());
  await user.keyboard("{Enter}");
  await button("Withdraw");
  expect(document.activeElement).toHaveTextContent(/^Waiting for review/);
  await user.keyboard("{Enter}");
  expect(sent(calls)).toHaveLength(1);

  await press(user, "Withdraw");
  await button("Submit for review");
  expect(document.activeElement).toHaveTextContent(/^Not reviewed/);
  await user.keyboard("{Enter}");
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(sent(calls).map(({ body }) => body)).toEqual([
    { version: 2, comment: "", case_created_at: AT },
    { case_created_at: AT },
  ]);
});

test.each([
  ["Approve version 2", "approved", { ...APPROVED }, "You approved version 2"],
  [
    "Ask for changes",
    "changes_requested",
    { ...NOT_REVIEWED, status: "changes_requested" },
    "You asked for changes to version 2",
  ],
])("the headline says what the reader just did (%s)", async (name, action, review, headline) => {
  const mine = made(action, "Because", 2, 2);
  const { calls, handlers } = fakeApi({
    ...api(),
    [`POST ${ONE}/reviews`]: () => {
      handlers[`GET ${ONE}`] = { body: { ...CASE, review } };
      handlers[`GET ${ONE}/reviews`] = { body: [mine] };
      return { status: 201, body: mine };
    },
  });
  const first = openApp("/p/web/reviews/TC-1", LEO);
  await first.user.type(await comment(), "Because");
  await press(first.user, name);
  await waitFor(async () => expect(await heading(headline)).toHaveFocus());
  await first.user.keyboard("{Enter}");
  expect(sent(calls)).toHaveLength(1);
  await expectAccessible(first.container);
  // Someone else ends a later review of the same version.
  handlers[`GET ${ONE}/reviews`] = { body: [made(action, "Again", 2, 5), mine] };
  await reload(first.queryClient);
  expect(await heading("TC-1 is not waiting for review")).toBeVisible();
  first.unmount();
  // And for anyone who opens it later.
  handlers[`GET ${ONE}/reviews`] = { body: [mine] };
  openApp("/p/web/reviews/TC-1", LEO);
  expect(await heading("TC-1 is not waiting for review")).toBeVisible();
});

test.each([
  ["qa_lead", true],
  ["qa_engineer", false],
])("only someone who may delete reads why this case cannot be (%s)", async (role, isTold) => {
  fakeApi(api(role, fresh({ ...NOT_REVIEWED, has_history: true })));
  openApp("/p/web/cases/TC-1", MIA);
  await button("Archive");
  const why = "Cannot be deleted, because it has a review history.";
  expect(Boolean(screen.queryByText(why))).toBe(isTold);
  expect(screen.queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();
});

test.each([
  ["viewer", true],
  ["qa_engineer", true],
  ["qa_lead", false],
])("the review says who decides to those who cannot (%s)", async (role, isTold) => {
  fakeApi(api(role));
  openApp("/p/web/reviews/TC-1", MIA);
  await screen.findByText("No version was approved yet, so this is the whole test case.");
  const who = "Only a QA lead or admin can approve this version or ask for changes.";
  expect(Boolean(screen.queryByText(who))).toBe(isTold);
});

test.each(["/p/web/cases/TC-1", "/p/web/reviews/TC-1"])(
  "only a deleted case is called deleted (%s)",
  async (path) => {
    const { handlers } = fakeApi(api());
    const { queryClient } = openApp(path, LEO);
    await comment();
    for (const other of [
      apiError(404, "Project not found.", [], "not_found"),
      { status: 404, body: "<html>" },
    ]) {
      handlers[`GET ${ONE}`] = other;
      await reload(queryClient);
      expect(queryClient.getQueryState(["project", 1, "case", "TC-1"])?.status).toBe("error");
      expect(screen.queryByText(/was deleted/)).not.toBeInTheDocument();
    }
    handlers[`GET ${ONE}`] = GONE;
    await reload(queryClient);
    expect(await heading("TC-1 was deleted")).toBeVisible();
  },
);

test("a viewer is not offered to write about another version", async () => {
  const free = { ...CASE, review: NOT_REVIEWED };
  const { handlers } = fakeApi(api("viewer", free));
  const { queryClient } = openApp("/p/web/reviews/TC-1", MIA);
  await heading("TC-1 is not waiting for review");
  handlers[`GET ${ONE}`] = { body: { ...free, title: "Edited", version: 3 } };
  await reload(queryClient);
  expect(await heading("Review TC-1 Edited")).toBeVisible();
  expect(screen.queryByRole("button", { name: /^Write about/ })).not.toBeInTheDocument();
});
