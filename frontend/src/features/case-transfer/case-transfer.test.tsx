/** Slice S06: the import wizard, and the export of the list. */
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import type { UserEvent } from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { expireSession, startSession, type User } from "../../lib/session";
import { apiError, expectAccessible, fakeApi, openApp } from "../../test/app";
import type { Preview } from "./api";
import { usualSeparator } from "./SeparatorField";
import { decode } from "./files";

const LEO: User = { id: 2, email: "leo@example.com", name: "Leo", is_superadmin: false };
const CASES = "/api/v1/projects/1/test-cases";
const PREVIEW = `POST ${CASES}/import/preview`;
const IMPORT = `POST ${CASES}/import`;
const LIST = `GET ${CASES}/search?archived=false&limit=50`;
const EMPTY_LIST = { items: [], total: 0, next_cursor: null };

const api = (role = "qa_lead") => ({
  "GET /api/v1/projects": { body: [{ id: 1, name: "Web shop", slug: "web", role }] },
  [`GET /api/v1/projects/1/tags`]: { body: [] },
  [LIST]: { body: EMPTY_LIST },
});

const plan = (row: number, more: Partial<Preview["cases"][number]> = {}) => ({
  row,
  key: `SHOP-${row}`,
  title: `Case ${row}`,
  steps: 2,
  outcome: "new" as const,
  changes: [],
  notes: [],
  errors: [],
  ...more,
});

const mapping: Preview["mapping"] = {
  columns: { Key: "key", Name: "title", Prio: "priority" },
  values: { priority: {}, kind: {}, status: {} },
  key_prefix: "",
};

const PLAN: Preview = {
  layout: "other",
  columns: [
    { name: "Key", samples: ["SHOP-2"] },
    { name: "Name", samples: ["Cambiar la contraseña", "Pay"] },
    { name: "Prio", samples: ["High"] },
    { name: "Owner", samples: [] },
  ],
  mapping,
  needs_title: false,
  unknown_values: [],
  unused_columns: [{ name: "Owner", cases: 3 }],
  suite_tags: [],
  suite_rows: 0,
  skipped_rows: 0,
  counts: { new: 2, changed: 1, unchanged: 0, error: 0 },
  warnings: ["1 approved case will need a new review."],
  without_key: 1,
  cases: [
    plan(2),
    plan(3, { key: null }),
    plan(4, { outcome: "changed", changes: ["title"], notes: ["It is approved now."] }),
  ],
  preview_hash: "hash-1",
};

const WITH_ERRORS: Preview = {
  ...PLAN,
  counts: { new: 2, changed: 1, unchanged: 0, error: 2 },
  cases: [
    ...PLAN.cases,
    plan(5, { outcome: "error", errors: [{ row: 5, message: "Title: This is missing." }] }),
    plan(6, { outcome: "error", errors: [{ row: 8, message: "Priority is different." }] }),
  ],
};

const RESULT = { created: 2, updated: 1, unchanged: 0, errors: 0, skipped: [] };

const file = (content: BlobPart = "Key,Name\n", name = "cases.csv") => new File([content], name);
const button = (name: string | RegExp) => screen.getByRole("button", { name });
const heading = (name: string) => screen.findByRole("heading", { level: 2, name });
const sent = (calls: { call: string; body: unknown }[], call: string) =>
  calls.filter((one) => one.call === call).map(({ body }) => body as Record<string, unknown>);

async function choose(user: UserEvent, picked = file()) {
  await user.upload(await screen.findByLabelText(/^(File|Another file)$/), picked);
}

/** As far as the preview. */
async function toPreview(user: UserEvent, picked?: File) {
  await choose(user, picked);
  await heading("Columns and values");
  await user.click(button("Preview"));
  await heading("Preview");
}

/** The headers of a request, which `fakeApi` does not keep. */
function recordKeys() {
  const keys: (string | undefined)[] = [];
  const fake = globalThis.fetch;
  vi.stubGlobal("fetch", (url: string, init: RequestInit) => {
    if (url.endsWith("/import")) {
      keys.push((init.headers as Record<string, string>)["Idempotency-Key"]);
    }
    return fake(url, init);
  });
  return keys;
}

test("a lead goes from the file to the result", async () => {
  const { calls } = fakeApi({
    ...api(),
    [PREVIEW]: { body: PLAN },
    [IMPORT]: { body: RESULT },
  });
  const keys = recordKeys();
  const { user, container, router } = openApp("/p/web/cases", LEO);
  await user.click(await screen.findByRole("link", { name: "Import" }));
  await heading("Choose a file");
  expect(screen.getByText(/up to 5 MB, 5,000 test cases and 50,000 steps/)).toBeVisible();
  await expectAccessible(container);

  await choose(user);
  expect(await heading("Columns and values")).toHaveFocus();
  expect(screen.getByLabelText("Name")).toHaveValue("title");
  expect(screen.getByLabelText("Name")).toHaveAccessibleDescription(
    "For example: Cambiar la contraseña | Pay",
  );
  await expectAccessible(container);
  await user.selectOptions(screen.getByLabelText("Owner"), "tag");
  await user.click(button("Preview"));

  expect(await heading("Preview")).toHaveFocus();
  expect(screen.getByText("2 new, 1 changed, 0 unchanged, 0 with errors")).toBeVisible();
  expect(screen.getByText("1 approved case will need a new review.")).toBeVisible();
  expect(screen.getByText("The column Owner, which 3 cases use")).toBeVisible();
  const rows = screen.getAllByRole("row");
  expect(rows[2]).toHaveTextContent("Automatic");
  expect(rows[3]).toHaveTextContent("Changed: titleIt is approved now.");
  await expectAccessible(container);

  await user.click(button("Import"));
  expect(await heading("Result")).toHaveFocus();
  expect(screen.getByText("2 cases created, 1 changed, 0 unchanged, 0 skipped")).toBeVisible();
  await expectAccessible(container);

  const chosen = { file_name: "cases.csv", format: "csv", content: "Key,Name\n" };
  expect(sent(calls, PREVIEW)).toEqual([
    chosen,
    { ...chosen, mapping: { ...mapping, columns: { ...mapping.columns, Owner: "tag" } } },
  ]);
  // What the last preview used, with its hash.
  expect(sent(calls, IMPORT)).toEqual([
    { ...chosen, mapping, preview_hash: "hash-1", skip_errors: false },
  ]);
  expect(keys).toEqual([expect.stringMatching(/^[0-9a-f]{32}$/)]);
  // Nothing is unsaved any more, so leaving does not ask.
  await user.click(screen.getByRole("link", { name: "All test cases" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/p/web/cases"));
});

test("cases with errors are only left out after a tick", async () => {
  const skipped = WITH_ERRORS.cases.slice(3);
  const { calls } = fakeApi({
    ...api(),
    [PREVIEW]: { body: WITH_ERRORS },
    [IMPORT]: { body: { ...RESULT, errors: 2, skipped } },
  });
  const { user } = openApp("/p/web/cases/import", LEO);
  await toPreview(user);
  await user.click(button("Import"));
  const tick = screen.getByLabelText("Import the other 3 cases");
  expect(tick).toHaveFocus();
  expect(tick).toHaveAccessibleDescription(/2 cases with errors will not be imported/);
  expect(sent(calls, IMPORT)).toEqual([]);

  await user.selectOptions(screen.getByLabelText("Show"), "error");
  expect(screen.getAllByRole("row")).toHaveLength(3);
  expect(screen.getByText("Title: This is missing.")).toBeVisible();
  expect(screen.getByText("Row 8: Priority is different.")).toBeVisible();

  await user.click(tick);
  await user.click(button("Import"));
  await heading("Result");
  expect(sent(calls, IMPORT)[0]).toMatchObject({ skip_errors: true });
  expect(screen.getByRole("region", { name: "Skipped because of errors" })).toHaveTextContent(
    "Title: This is missing.",
  );
});

test("a file without a title column cannot go on, and the columns can still be chosen", async () => {
  const none = { ...PLAN, mapping: { ...mapping, columns: {} }, needs_title: true, cases: [] };
  const { calls, handlers } = fakeApi({ ...api(), [PREVIEW]: { body: none } });
  const { user } = openApp("/p/web/cases/import", LEO);
  await choose(user);
  await heading("Columns and values");
  expect(screen.getByRole("alert")).toHaveTextContent("Choose the column with the title.");
  await user.click(button("Preview"));
  expect(sent(calls, PREVIEW)).toHaveLength(1);

  await user.selectOptions(screen.getByLabelText("Name"), "title");
  await user.selectOptions(screen.getByLabelText("Owner"), "title");
  expect(screen.getByLabelText("Owner")).toHaveAccessibleDescription(/Another column goes there/);
  await user.click(button("Preview"));
  expect(sent(calls, PREVIEW)).toHaveLength(1);

  await user.selectOptions(screen.getByLabelText("Owner"), "");
  handlers[PREVIEW] = { body: PLAN };
  await user.click(button("Preview"));
  await heading("Preview");
  expect(sent(calls, PREVIEW)[1]?.mapping).toMatchObject({ columns: { Name: "title" } });
});

test("values that the TMS does not know are asked about, also for a column chosen later", async () => {
  const blocker = { field: "priority" as const, value: "Blocker", cases: 2, meaning: null };
  const first = { ...PLAN, mapping: { ...mapping, columns: { Name: "title" as const } } };
  const { calls, handlers } = fakeApi({ ...api(), [PREVIEW]: { body: first } });
  const { user } = openApp("/p/web/cases/import", LEO);
  await choose(user);
  await heading("Columns and values");
  await user.selectOptions(screen.getByLabelText("Prio"), "priority");
  handlers[PREVIEW] = { body: { ...WITH_ERRORS, unknown_values: [blocker] } };
  await user.click(button("Preview"));

  const value = await screen.findByLabelText("Priority: Blocker");
  expect(value).toHaveAccessibleDescription("2 cases");
  expect(screen.getByText(/values that the TMS does not know. Choose/)).toBeVisible();
  await user.selectOptions(value, "critical");
  handlers[PREVIEW] = { body: { ...PLAN, unknown_values: [{ ...blocker, meaning: "critical" }] } };
  await user.click(button("Preview"));
  await heading("Preview");
  expect(sent(calls, PREVIEW)[2]?.mapping).toMatchObject({
    values: { priority: { Blocker: "critical" } },
  });

  // Going back keeps the choices.
  await user.click(button("Back"));
  expect(await screen.findByLabelText("Priority: Blocker")).toHaveValue("critical");
  await user.click(button("Back"));
  await user.click(await screen.findByRole("button", { name: "Go on with cases.csv" }));
  expect(await screen.findByLabelText("Priority: Blocker")).toHaveValue("critical");
  // Those of a column that is no longer the priority are not asked about.
  await user.selectOptions(screen.getByLabelText("Prio"), "");
  expect(screen.queryByLabelText("Priority: Blocker")).not.toBeInTheDocument();
});

test("a value left without a meaning is asked about once and does not block the preview", async () => {
  const blocker = { field: "priority" as const, value: "Blocker", cases: 2, meaning: null };
  fakeApi({ ...api(), [PREVIEW]: { body: { ...WITH_ERRORS, unknown_values: [blocker] } } });
  const { user } = openApp("/p/web/cases/import", LEO);
  await choose(user);
  expect(await screen.findByLabelText("Priority: Blocker")).toHaveValue("");
  await user.click(button("Preview"));
  await heading("Preview");
});

test("a Qase export has a prefix, a tick for its suites, and names what is left out", async () => {
  const columns = {
    "v2.id": "key" as const,
    title: "title" as const,
    suite: "suite" as const,
  };
  const qase: Preview = {
    ...PLAN,
    layout: "qase",
    columns: Object.keys(columns).map((name) => ({ name, samples: ["x"] })),
    mapping: { ...mapping, columns, key_prefix: "SHOP-" },
    suite_rows: 84,
    skipped_rows: 1,
  };
  const { calls } = fakeApi({ ...api(), [PREVIEW]: { body: qase } });
  const { user, container } = openApp("/p/web/cases/import", LEO);
  await choose(user, file("v2.id", "SHOP-2026-12-31.csv"));
  await heading("Columns and values");
  const prefix = screen.getByLabelText(/In front of keys/);
  expect(prefix).toHaveValue("SHOP-");
  expect(screen.queryByLabelText("suite")).not.toBeInTheDocument();
  const suites = screen.getByLabelText(/Add the path of the suite as a tag/);
  expect(suites).toBeChecked();
  await expectAccessible(container);
  await user.click(suites);
  await user.clear(prefix);
  await user.type(prefix, "SHOP{Enter}");
  expect(prefix).toHaveAccessibleDescription(/end with a hyphen, such as SHOP-/);
  await user.type(prefix, "-{Enter}");
  await heading("Preview");
  expect(sent(calls, PREVIEW)[1]?.mapping).toEqual({
    ...mapping,
    columns: { "v2.id": "key", title: "title" },
    key_prefix: "SHOP-",
  });
  expect(screen.getByText("84 rows that are suites and not cases")).toBeVisible();
  expect(screen.getByText("1 row without a key, a title and steps")).toBeVisible();
});

test("an outdated preview is replaced, and nothing is imported without another look", async () => {
  const { calls, handlers } = fakeApi({
    ...api(),
    [PREVIEW]: { body: PLAN },
    [IMPORT]: apiError(409, "The test cases changed.", [], "preview_outdated"),
  });
  const keys = recordKeys();
  const { user } = openApp("/p/web/cases/import", LEO);
  await toPreview(user);
  handlers[PREVIEW] = {
    body: { ...PLAN, counts: { ...PLAN.counts, new: 1, unchanged: 1 }, preview_hash: "hash-2" },
  };
  await user.click(button("Import"));
  expect(await screen.findByText(/Nothing was imported, because test cases changed/)).toBeVisible();
  expect(screen.getByText("1 new, 1 changed, 1 unchanged, 0 with errors")).toBeVisible();
  expect(screen.getByRole("heading", { level: 2, name: "Preview" })).toHaveFocus();
  expect(sent(calls, IMPORT)).toHaveLength(1);

  handlers[IMPORT] = { body: RESULT };
  await user.click(button("Import"));
  await heading("Result");
  expect(sent(calls, IMPORT)[1]).toMatchObject({ preview_hash: "hash-2" });
  expect(new Set(keys).size).toBe(2);
});

test("after a lost connection, trying again uses the same key, and a double click sends once", async () => {
  const { calls, handlers } = fakeApi({
    ...api(),
    [PREVIEW]: { body: PLAN },
    [IMPORT]: "offline",
  });
  const keys = recordKeys();
  const { user } = openApp("/p/web/cases/import", LEO);
  await toPreview(user);
  await user.click(button("Import"));
  expect(await screen.findByRole("alert")).toHaveTextContent("The server did not answer.");
  let answer: (reply: { body: unknown }) => void = () => undefined;
  handlers[IMPORT] = () => new Promise((resolve) => (answer = resolve));
  await user.dblClick(button("Try again"));
  expect(button("Importing")).toHaveAttribute("aria-disabled", "true");
  expect(sent(calls, IMPORT)).toHaveLength(2);
  act(() => answer({ body: RESULT }));
  await heading("Result");
  expect(keys).toHaveLength(2);
  expect(keys[0]).toBe(keys[1]);
});

/** A Qase export with a prefix from its name. */
const withPrefix = (key_prefix: string, hash = key_prefix): Preview => ({
  ...PLAN,
  mapping: { ...mapping, key_prefix },
  preview_hash: hash,
});
const prefixField = () => screen.getByLabelText(/In front of keys/);

test("another file gets its own prefix, and keeps the columns that were chosen", async () => {
  const { calls, handlers } = fakeApi({ ...api(), [PREVIEW]: { body: withPrefix("SHOP-") } });
  const { user } = openApp("/p/web/cases/import", LEO);
  await choose(user, file("a", "SHOP-2026-12-31.csv"));
  await heading("Columns and values");
  await user.selectOptions(screen.getByLabelText("Owner"), "tag");
  await user.click(button("Back"));
  handlers[PREVIEW] = { body: withPrefix("APP-") };
  await choose(user, file("b", "APP-2026-12-31.csv"));
  await heading("Columns and values");
  expect(prefixField()).toHaveValue("APP-");
  expect(screen.getByLabelText("Owner")).toHaveValue("tag");
  expect(
    screen.getByText("The columns and values that you chose for SHOP-2026-12-31.csv are kept."),
  ).toBeVisible();
  await user.click(button("Preview"));
  await heading("Preview");
  expect(sent(calls, PREVIEW).at(-1)?.mapping).toMatchObject({ key_prefix: "APP-" });
});

test("a prefix that was typed stays for another file, and the page says so", async () => {
  const { handlers } = fakeApi({ ...api(), [PREVIEW]: { body: withPrefix("SHOP-") } });
  const { user } = openApp("/p/web/cases/import", LEO);
  await choose(user, file("a", "SHOP-2026-12-31.csv"));
  await heading("Columns and values");
  await user.clear(prefixField());
  await user.type(prefixField(), "WEB-");
  await user.click(button("Back"));
  handlers[PREVIEW] = { body: withPrefix("APP-") };
  await choose(user, file("b", "APP-2026-12-31.csv"));
  await heading("Columns and values");
  expect(prefixField()).toHaveValue("WEB-");
  expect(
    screen.getByText(
      /^The prefix WEB- that you typed for SHOP-2026-12-31.csv is kept. .* The name of this file suggests APP-.$/,
    ),
  ).toBeVisible();
});

test("the same import keeps its key over Back, the same file again and a new sign-in", async () => {
  const { handlers } = fakeApi({ ...api(), [PREVIEW]: { body: PLAN }, [IMPORT]: "offline" });
  const keys = recordKeys();
  const { user, container } = openApp("/p/web/cases/import", LEO);
  const importAgain = async (count: number) => {
    await user.click(button("Preview"));
    await heading("Preview");
    await user.click(button("Import"));
    await waitFor(() => expect(keys).toHaveLength(count));
    await screen.findByRole("alert");
  };
  await choose(user);
  await heading("Columns and values");
  await importAgain(1);
  await user.click(button("Back"));
  await importAgain(2);
  await user.click(button("Back"));
  await user.click(button("Back"));
  await choose(user);
  await heading("Columns and values");
  await importAgain(3);
  act(() => expireSession("token-of-Leo", true));
  await screen.findByRole("heading", { name: /Sign in/ });
  act(() => startSession({ token: "token-of-Leo", user: LEO }));
  await heading("Columns and values");
  await importAgain(4);
  expect(new Set(keys).size).toBe(1);

  // Another plan is another import. The one without an answer may be in the TMS already.
  await user.click(button("Back"));
  handlers[PREVIEW] = { body: { ...PLAN, preview_hash: "hash-2" } };
  await user.click(button("Preview"));
  expect(await screen.findByText(/^The last import got no answer and may have worked/)).toBeVisible();
  handlers[IMPORT] = { body: RESULT };
  await user.click(button("Import"));
  const look = screen.getByLabelText("I looked at the test cases and want to import this");
  expect(look).toHaveFocus();
  expect(look).toHaveAccessibleDescription("Look at the test cases first, then tick this.");
  expect(keys).toHaveLength(4);
  expect(screen.getByRole("link", { name: "Look at the test cases" })).toHaveAttribute(
    "href",
    "/p/web/cases",
  );
  await expectAccessible(container);
  await user.click(look);
  await user.click(button("Import"));
  await heading("Result");
  expect(new Set(keys).size).toBe(2);
});

test("a refused import says nothing about the one before it that got no answer", async () => {
  const { handlers } = fakeApi({ ...api(), [PREVIEW]: { body: PLAN }, [IMPORT]: "offline" });
  const { user } = openApp("/p/web/cases/import", LEO);
  await toPreview(user);
  await user.click(button("Import"));
  await screen.findByRole("alert");
  await user.click(button("Back"));
  handlers[PREVIEW] = { body: { ...PLAN, preview_hash: "hash-2" } };
  await user.click(button("Preview"));
  const look = await screen.findByLabelText(/^I looked at the test cases/);
  await user.click(look);
  handlers[PREVIEW] = { body: { ...PLAN, preview_hash: "hash-3" } };
  handlers[IMPORT] = apiError(409, "The test cases changed.", [], "preview_outdated");
  await user.click(button("Import"));
  await screen.findByText(/This is a new preview/);
  expect(screen.getByLabelText(/^I looked at the test cases/)).not.toBeChecked();
});

test("leaving after an import without an answer says that it may have worked", async () => {
  const { handlers } = fakeApi({ ...api(), [PREVIEW]: { body: PLAN } });
  let answer: (reply: "offline") => void = () => undefined;
  handlers[IMPORT] = () => new Promise((resolve) => (answer = resolve));
  const { user } = openApp("/p/web/cases/import", LEO);
  await toPreview(user);
  const leave = async () => {
    await user.click(screen.getByRole("link", { name: "Test cases" }));
    return screen.findByRole("dialog", { name: "Leave the import?" });
  };
  const stay = () => user.click(button("Cancel"));
  expect(await leave()).toHaveTextContent("Nothing was imported yet.");
  await stay();
  await user.click(button("Import"));
  expect(await leave()).toHaveTextContent("The import is running and may still finish.");
  await stay();
  act(() => answer("offline"));
  await screen.findByRole("alert");
  const dialog = await leave();
  expect(dialog).toHaveTextContent("The last import got no answer and may have worked. Look at the");
  expect(dialog).not.toHaveTextContent("Nothing was imported");
});

const signOutAndIn = async () => {
  act(() => expireSession("token-of-Leo", true));
  await screen.findByRole("heading", { name: /Sign in/ });
  act(() => startSession({ token: "token-of-Leo", user: LEO }));
};
const look = () => screen.queryByLabelText(/^I looked at the test cases/);
const OTHER_PLAN = { body: { ...PLAN, preview_hash: "hash-2" } };

test.each(["never", "while signed out"])(
  "an import that runs when the session ends may have worked, with its answer %s",
  async (when) => {
    const { handlers } = fakeApi({ ...api(), [PREVIEW]: { body: PLAN } });
    let answer: (reply: { body: unknown }) => void = () => undefined;
    handlers[IMPORT] = () => new Promise((resolve) => (answer = resolve));
    const { user } = openApp("/p/web/cases/import", LEO);
    await toPreview(user);
    await user.click(button("Import"));
    act(() => expireSession("token-of-Leo", true));
    await screen.findByRole("heading", { name: /Sign in/ });
    if (when !== "never") {
      await act(async () => {
        answer({ body: RESULT });
        await new Promise((resolve) => setTimeout(resolve, 50));
      });
    }
    act(() => startSession({ token: "token-of-Leo", user: LEO }));
    await heading("Columns and values");
    handlers[PREVIEW] = OTHER_PLAN;
    await user.click(button("Preview"));
    await heading("Preview");
    expect(look()).toBeVisible();
    expect(screen.getByText(/^The last import got no answer/)).toBeVisible();
  },
);

const SAFE = "“Try again” is safe: it does not import twice.";
const NO_KEY = /^1 new case has no key\./;

test.each([
  ["a lost connection", "offline" as const],
  ["a 500", apiError(500, "Something went wrong.", [], "internal_error")],
  ["a 504 without our format", { status: 504, body: "" }],
])("after %s, the page says that the import may have worked and can be tried again", async (_, reply) => {
  const { handlers } = fakeApi({ ...api(), [PREVIEW]: { body: PLAN }, [IMPORT]: reply });
  const keys = recordKeys();
  const { user, container } = openApp("/p/web/cases/import", LEO);
  await toPreview(user);
  expect(
    screen.getByText("Test cases that are not in the file stay as they are. An import cannot be undone."),
  ).toBeVisible();
  expect(screen.getByText(NO_KEY)).toHaveTextContent("Importing this file again would create it again.");
  await user.click(button("Import"));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    `The import may have worked all the same. ${SAFE}`,
  );
  expect(screen.getByText(NO_KEY)).toHaveTextContent("Trying this import again does not create it twice.");
  await expectAccessible(container);

  await user.click(button("Back"));
  await heading("Columns and values");
  expect(screen.queryByText(/got no answer/)).not.toBeInTheDocument();
  await user.click(button("Preview"));
  await heading("Preview");
  expect(
    screen.getByText(
      "The last import got no answer and may have worked. Importing now is safe: it does not import twice.",
    ),
  ).toBeVisible();
  expect(screen.getByText(NO_KEY)).toHaveTextContent("does not create it twice");
  expect(look()).not.toBeInTheDocument();

  // This answer is certain, but only for itself.
  handlers[IMPORT] = apiError(503, "The server is busy.", [], "busy");
  await user.click(button("Import"));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    `The server is busy.An earlier attempt got no answer and may have worked. ${SAFE}`,
  );
  handlers[IMPORT] = { body: RESULT };
  await user.click(button("Try again"));
  await heading("Result");
  expect(keys).toHaveLength(3);
  expect(new Set(keys).size).toBe(1);
});

test.each([
  [503, "busy"],
  [409, "conflict"],
  [413, "payload_too_large"],
])("an answer of %i %s does not say that the import may have worked", async (status, code) => {
  const refused = apiError(status, "Not now.", [], code);
  fakeApi({ ...api(), [PREVIEW]: { body: PLAN }, [IMPORT]: refused });
  const { user } = openApp("/p/web/cases/import", LEO);
  await toPreview(user);
  await user.click(button("Import"));
  expect((await screen.findByRole("alert")).textContent).toBe("Not now.");
  expect(screen.queryByText(/may have worked/)).not.toBeInTheDocument();
  expect(screen.getByText(NO_KEY)).toHaveTextContent("would create it again");
});

test("an import without an answer is still known after a new sign-in", async () => {
  const { handlers } = fakeApi({ ...api(), [PREVIEW]: { body: PLAN }, [IMPORT]: "offline" });
  const { user } = openApp("/p/web/cases/import", LEO);
  await toPreview(user);
  await user.click(button("Import"));
  await screen.findByRole("alert");
  await signOutAndIn();
  await heading("Columns and values");
  handlers[PREVIEW] = OTHER_PLAN;
  await user.click(button("Preview"));
  await heading("Preview");
  expect(look()).toBeVisible();
});

test("an outdated preview says that the same import did not work before either", async () => {
  const { handlers } = fakeApi({ ...api(), [PREVIEW]: { body: PLAN }, [IMPORT]: "offline" });
  const { user } = openApp("/p/web/cases/import", LEO);
  await toPreview(user);
  await user.click(button("Import"));
  await screen.findByRole("alert");
  handlers[PREVIEW] = OTHER_PLAN;
  handlers[IMPORT] = apiError(409, "The test cases changed.", [], "preview_outdated");
  await user.click(button("Try again"));
  await screen.findByText(/This is a new preview/);
  expect(look()).not.toBeInTheDocument();
});

test.each([
  [503, "busy"],
  [413, "payload_too_large"],
])("a server that answers %i %s imported nothing, but an earlier attempt may have", async (status, code) => {
  const refused = apiError(status, "Not now.", [], code);
  const { handlers } = fakeApi({ ...api(), [PREVIEW]: { body: PLAN }, [IMPORT]: refused });
  const { user } = openApp("/p/web/cases/import", LEO);
  await toPreview(user);
  const preview = async (next: typeof OTHER_PLAN) => {
    handlers[PREVIEW] = next;
    await user.click(button("Back"));
    await user.click(button("Preview"));
    await heading("Preview");
  };
  const importOnce = async () => {
    await user.click(button(/^(Import|Try again)$/));
    await screen.findByRole("alert");
  };
  await importOnce();
  await preview(OTHER_PLAN);
  expect(look()).not.toBeInTheDocument();
  handlers[IMPORT] = "offline";
  await importOnce();
  handlers[IMPORT] = refused;
  await importOnce();
  await screen.findByText("Not now.");
  await preview({ body: PLAN });
  expect(look()).toBeVisible();
});

test("a long upload says that the file is being sent, and not that the server sleeps", async () => {
  fakeApi({ ...api(), [PREVIEW]: "never" });
  const { user } = openApp("/p/web/cases/import", LEO);
  await choose(user);
  expect(await screen.findByText(/^The file is being sent/, {}, { timeout: 4000 })).toBeVisible();
  expect(screen.queryByText(/The server sleeps/)).not.toBeInTheDocument();
});

test("suites with a changed tag are shown with their whole path", async () => {
  const suite = (n: number) => ({ path: `Shop/Suite ${n}, old`, tag: `suite: …/${n} ~abcdef`, cases: n });
  const { handlers } = fakeApi({
    ...api(),
    [PREVIEW]: { body: { ...PLAN, suite_tags: [suite(1), suite(2)] } },
  });
  const { user, container } = openApp("/p/web/cases/import", LEO);
  await toPreview(user);
  expect(screen.getByText("2 suites get a changed tag")).toBeVisible();
  expect(screen.getByRole("row", { name: "Shop/Suite 2, old suite: …/2 ~abcdef 2" })).toBeVisible();
  await expectAccessible(container);
  // Many of them do not push the test cases away.
  await user.click(button("Back"));
  handlers[PREVIEW] = { body: { ...PLAN, suite_tags: Array.from({ length: 81 }, (_, n) => suite(n)) } };
  await user.click(button("Preview"));
  const summary = await screen.findByText("81 suites get a changed tag");
  expect(summary.closest("details")).not.toHaveAttribute("open");
});

test("importing the same file once more on purpose has a new key", async () => {
  fakeApi({ ...api(), [PREVIEW]: { body: PLAN }, [IMPORT]: { body: RESULT } });
  const keys = recordKeys();
  const { user } = openApp("/p/web/cases/import", LEO);
  await toPreview(user);
  await user.click(button("Import"));
  await heading("Result");
  await user.click(button("Import another file"));
  await heading("Choose a file");
  await toPreview(user);
  await user.click(button("Import"));
  await heading("Result");
  expect(new Set(keys).size).toBe(2);
});

test("a file that is too large to keep has to be chosen again, and the page says so", async () => {
  fakeApi({ ...api(), [PREVIEW]: { body: PLAN }, [IMPORT]: "offline" });
  const keys = recordKeys();
  const { user } = openApp("/p/web/cases/import", LEO);
  const large = file("LARGE", "large.csv");
  await choose(user, large);
  await heading("Columns and values");
  await user.selectOptions(screen.getByLabelText("Owner"), "tag");
  await user.click(button("Preview"));
  await heading("Preview");
  await user.click(button("Import"));
  await screen.findByRole("alert");
  const real = Storage.prototype.setItem;
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(function (this: Storage, key, value) {
    if (value.includes("LARGE")) throw new DOMException("Full", "QuotaExceededError");
    real.call(this, key, value);
  });
  act(() => expireSession("token-of-Leo", true));
  await screen.findByRole("heading", { name: /Sign in/ });
  act(() => startSession({ token: "token-of-Leo", user: LEO }));
  await heading("Choose a file");
  expect(
    screen.getByText(/^large.csv was too large to keep while you were signed out. Choose it again./),
  ).toBeVisible();
  await choose(user, large);
  await heading("Columns and values");
  expect(screen.getByLabelText("Owner")).toHaveValue("tag");
  await user.click(button("Preview"));
  await heading("Preview");
  await user.click(button("Import"));
  await waitFor(() => expect(keys).toHaveLength(2));
  expect(new Set(keys).size).toBe(1);
});

test("a preview that fails can be tried again with the same choices", async () => {
  const { handlers } = fakeApi({ ...api(), [PREVIEW]: { body: PLAN } });
  const { user } = openApp("/p/web/cases/import", LEO);
  await choose(user);
  await heading("Columns and values");
  await user.selectOptions(screen.getByLabelText("Owner"), "tag");
  let answer: (reply: "offline") => void = () => undefined;
  handlers[PREVIEW] = () => new Promise((resolve) => (answer = resolve));
  await user.click(button("Preview"));
  expect(await screen.findByText("Checking 3 cases")).toBeVisible();
  act(() => answer("offline"));
  expect(await screen.findByRole("alert")).toHaveTextContent("The server did not answer.");
  expect(screen.getByLabelText("Owner")).toHaveValue("tag");
  handlers[PREVIEW] = { body: PLAN };
  await user.click(button("Try again"));
  await heading("Preview");
});

test("a file over 5 MB is refused before it is sent, also when only its accents make it so", async () => {
  const { calls } = fakeApi(api());
  const { user } = openApp("/p/web/cases/import", LEO);
  for (const bytes of [new Uint8Array(5 * 1024 * 1024 + 1), new Uint8Array(4 * 1024 * 1024).fill(0xf1)]) {
    await choose(user, file(bytes));
    expect(await screen.findByRole("alert")).toHaveTextContent("This file is larger than 5 MB.");
  }
  expect(sent(calls, PREVIEW)).toEqual([]);
});

test("a file that cannot be read says why, and another one can be chosen", async () => {
  const message = "This file cannot be read as CSV. Look at the quotes in row 3, near line 3.";
  const { handlers } = fakeApi({
    ...api(),
    [PREVIEW]: apiError(422, message, [{ field: "content", message }]),
  });
  const { user } = openApp("/p/web/cases/import", LEO);
  await choose(user);
  expect(await screen.findByRole("alert")).toHaveTextContent(message);
  expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  handlers[PREVIEW] = "offline";
  await choose(user);
  expect(await screen.findByText(/did not answer/)).toBeVisible();
  handlers[PREVIEW] = { body: PLAN };
  await user.click(button("Try again"));
  await heading("Columns and values");
});

test("a JSON file has no columns to choose, and an empty one says so", async () => {
  const none = { ...PLAN, layout: "tms" as const, columns: [], cases: [], unused_columns: [] };
  const { calls } = fakeApi({ ...api(), [PREVIEW]: { body: none } });
  const { user } = openApp("/p/web/cases/import", LEO);
  await choose(user, file("{}", "cases.json"));
  await heading("Preview");
  expect(screen.getByRole("heading", { name: "The file has no cases" })).toBeVisible();
  expect(screen.queryByRole("button", { name: "Import" })).not.toBeInTheDocument();
  expect(sent(calls, PREVIEW)).toEqual([
    { file_name: "cases.json", format: "json", content: "{}" },
  ]);
  await user.click(button("Back"));
  await heading("Choose a file");
});

test("a JSON file is checked again after the session expired", async () => {
  const json = { ...PLAN, layout: "tms" as const, columns: [], unused_columns: [] };
  const { calls, handlers } = fakeApi({ ...api(), [PREVIEW]: { body: json } });
  const { user } = openApp("/p/web/cases/import", LEO);
  await choose(user, file("{}", "cases.json"));
  await heading("Preview");
  act(() => expireSession("token-of-Leo", true));
  await screen.findByRole("heading", { name: /Sign in/ });
  act(() => startSession({ token: "token-of-Leo", user: LEO }));
  await heading("Choose a file");
  handlers[PREVIEW] = "offline";
  await user.click(button("Go on with cases.json"));
  expect(await screen.findByText(/did not answer/)).toBeVisible();
  handlers[PREVIEW] = { body: json };
  await user.click(button("Try again"));
  await heading("Preview");
  expect(screen.getByText("Showing 3 of 3")).toBeVisible();
  expect(sent(calls, PREVIEW)).toHaveLength(3);
});

test("when nothing would change, there is nothing to import", async () => {
  const same = {
    ...PLAN,
    counts: { new: 0, changed: 0, unchanged: 1, error: 0 },
    cases: [plan(2, { outcome: "unchanged" })],
  };
  fakeApi({ ...api(), [PREVIEW]: { body: same } });
  const { user } = openApp("/p/web/cases/import", LEO);
  await toPreview(user);
  expect(screen.getByText(/There is nothing to import/)).toBeVisible();
  expect(screen.queryByRole("button", { name: "Import" })).not.toBeInTheDocument();
});

test("a long preview shows its rows bit by bit", async () => {
  const cases = Array.from({ length: 250 }, (_, index) => plan(index + 2));
  fakeApi({ ...api(), [PREVIEW]: { body: { ...PLAN, cases } } });
  const { user } = openApp("/p/web/cases/import", LEO);
  await toPreview(user);
  expect(screen.getByText("Showing 100 of 250")).toBeVisible();
  await user.click(button("Show more"));
  await user.click(button("Show more"));
  expect(screen.getByText("Showing 250 of 250")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Show more" })).not.toBeInTheDocument();
});

test("leaving asks first, and an expired session keeps the file and the choices", async () => {
  fakeApi({ ...api(), [PREVIEW]: { body: PLAN } });
  const { user, router } = openApp("/p/web/cases/import", LEO);
  await choose(user);
  await heading("Columns and values");
  await user.selectOptions(screen.getByLabelText("Owner"), "tag");
  await user.click(screen.getByRole("link", { name: "Test cases" }));
  const dialog = await screen.findByRole("dialog", { name: "Leave the import?" });
  await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
  expect(router.state.location.pathname).toBe("/p/web/cases/import");

  act(() => expireSession("token-of-Leo", true));
  await screen.findByRole("heading", { name: /Sign in/ });
  act(() => startSession({ token: "token-of-Leo", user: LEO }));
  expect(await screen.findByText("Your file and what you chose are still here.")).toBeVisible();
  expect(screen.getByLabelText("Owner")).toHaveValue("tag");
  await user.click(button("Preview"));
  await heading("Preview");
});

test.each(["qa_engineer", "viewer"])("a %s exports but does not import", async (role) => {
  fakeApi(api(role));
  const { user, router } = openApp("/p/web/cases", LEO);
  expect(await screen.findByRole("button", { name: "Export" })).toBeVisible();
  expect(screen.queryByRole("link", { name: "Import" })).not.toBeInTheDocument();
  await act(() => router.navigate("/p/web/cases/import"));
  expect(
    await screen.findByRole("heading", { name: "You cannot import test cases in Web shop" }),
  ).toBeVisible();
  await user.click(screen.getByRole("link", { name: "All test cases" }));
});

/** What was saved as a file, by its name. */
function recordDownloads() {
  const saved: { name: string; content: Blob }[] = [];
  let last = new Blob();
  URL.createObjectURL = (content) => {
    last = content as Blob;
    return "blob:test";
  };
  URL.revokeObjectURL = () => undefined;
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
    saved.push({ name: this.download, content: last });
  });
  return saved;
}

test("the export has the filters of the list, and can be tried again", async () => {
  const saved = recordDownloads();
  const list = `GET ${CASES}/search?archived=false&limit=50&q=pay&tags=smoke&sort=title`;
  const exportUrl = (format: string) =>
    `GET ${CASES}/export?archived=false&format=${format}${format === "csv" ? "&separator=comma" : ""}&q=pay&tags=smoke&sort=title`;
  const { handlers } = fakeApi({
    ...api("viewer"),
    [list]: { body: { ...EMPTY_LIST, total: 12 } },
    [exportUrl("csv")]: "never",
    [exportUrl("json")]: { body: { cases: [] } },
  });
  const { user, container } = openApp("/p/web/cases?q=pay&tag=smoke&sort=title", LEO);
  await screen.findByText("0 test cases");
  await user.click(button("Export"));
  const dialog = screen.getByRole("dialog", { name: "Export test cases" });
  expect(dialog).toHaveTextContent("12 test cases that match the filters");
  await expectAccessible(container);
  await user.click(button("Download JSON"));
  expect(await screen.findByText("The file was downloaded.")).toBeVisible();
  expect(saved.map(({ name }) => name)).toEqual(["web-test-cases.json"]);
  expect(await saved[0]?.content.text()).toBe('{"cases":[]}');

  let answer: (reply: "offline") => void = () => undefined;
  handlers[exportUrl("csv")] = () => new Promise((resolve) => (answer = resolve));
  await user.click(button("Download CSV"));
  expect(await screen.findByText("Preparing the export")).toBeVisible();
  act(() => answer("offline"));
  expect(await within(dialog).findByRole("alert")).toHaveTextContent("did not answer");
  handlers[exportUrl("csv")] = { body: "key,title" };
  await user.click(button("Try CSV again"));
  await screen.findByText("The file was downloaded.");
  expect(saved.at(-1)?.name).toBe("web-test-cases.csv");
});

test("an empty list has nothing to export", async () => {
  fakeApi(api("viewer"));
  const { user } = openApp("/p/web/cases", LEO);
  await screen.findByText("No test cases yet");
  await user.click(button("Export"));
  expect(screen.getByText(/No cases match/)).toBeVisible();
  expect(screen.queryByRole("button", { name: /Download/ })).not.toBeInTheDocument();
});

test("accents are right in every encoding", () => {
  const text = "Cambiar la contraseña";
  const utf8 = new TextEncoder().encode(text);
  const marked = new Uint8Array([0xef, 0xbb, 0xbf, ...utf8]);
  // In Windows-1252, ñ and € are one byte each.
  const windows = Uint8Array.from([...`${text} `].map((sign) => sign.charCodeAt(0)));
  expect(decode(utf8.buffer)).toBe(text);
  expect(decode(marked.buffer)).toBe(text);
  expect(decode(new Uint8Array([...windows, 0x80]).buffer)).toBe(`${text} €`);
});

const SEPARATOR = "Your spreadsheet program separates columns with";

test.each([
  ["en-US", "comma"],
  ["es-MX", "comma"],
  ["es-CO", "semicolon"],
  ["de-DE", "semicolon"],
  ["fr", "semicolon"],
])("a browser in %s suggests the %s", (language, separator) => {
  vi.spyOn(navigator, "language", "get").mockReturnValue(language);
  expect(usualSeparator()).toBe(separator);
});

test("the export asks for the separator of the language, or the one that was chosen", async () => {
  vi.spyOn(navigator, "language", "get").mockReturnValue("es-CO");
  const saved = recordDownloads();
  const url = (separator: string) =>
    `GET ${CASES}/export?archived=false&format=csv&separator=${separator}`;
  const { calls } = fakeApi({
    ...api("viewer"),
    [`GET ${CASES}/search?archived=false&limit=50`]: { body: { ...EMPTY_LIST, total: 2 } },
    [url("semicolon")]: { body: "key;title" },
    [url("comma")]: { body: "key,title" },
  });
  const { user, container } = openApp("/p/web/cases", LEO);
  await user.click(await screen.findByRole("button", { name: "Export" }));
  expect(screen.getByLabelText(SEPARATOR)).toHaveValue("semicolon");
  await user.click(button("Download CSV"));
  await waitFor(() => expect(saved).toHaveLength(1));
  await user.selectOptions(screen.getByLabelText(SEPARATOR), "comma");
  await user.click(button("Download CSV"));
  await waitFor(() => expect(saved).toHaveLength(2));
  expect([sent(calls, url("semicolon")), sent(calls, url("comma"))].map((c) => c.length)).toEqual([1, 1]);
  await expectAccessible(container);
});

test("the sample file has the separator of the language, or the one that was chosen", async () => {
  vi.spyOn(navigator, "language", "get").mockReturnValue("es-CO");
  const saved = recordDownloads();
  fakeApi(api());
  const { user } = openApp("/p/web/cases/import", LEO);
  expect(await screen.findByLabelText(SEPARATOR)).toHaveValue("semicolon");
  expect(screen.getByLabelText(SEPARATOR)).toHaveAccessibleDescription(/Only for the sample file/);
  await user.click(button("Download a sample file"));
  await user.selectOptions(screen.getByLabelText(SEPARATOR), "comma");
  await user.click(button("Download a sample file"));
  expect(saved.map(({ name }) => name)).toEqual(Array(2).fill("sample-test-cases.csv"));
  const [semicolons = [], commas = []] = await Promise.all(
    saved.map(async ({ content }) => {
      expect([...new Uint8Array(await content.arrayBuffer()).slice(0, 3)]).toEqual([0xef, 0xbb, 0xbf]);
      return (await content.text()).trim().split("\n");
    }),
  );
  expect(semicolons[0]).toBe("Key;Title;Preconditions;Priority;Kind;Status;Tags;Step;Action;Data;Expected");
  expect(commas[0]).toBe("Key,Title,Preconditions,Priority,Kind,Status,Tags,Step,Action,Data,Expected");
  for (const [lines, sign] of [[semicolons, ";"], [commas, ","]] as const) {
    expect(lines).toHaveLength(5);
    for (const line of lines) expect(line.replace(/"[^"]*"/g, "").split(sign)).toHaveLength(11);
    expect(lines[1]).toContain(`${sign}"checkout, smoke"${sign}`);
  }
});

test("too many steps say so on the page with the columns, and the choices stay", async () => {
  const message =
    "The file has 60,000 steps, and the limit is 50,000. Split it into smaller files.";
  const { handlers } = fakeApi({ ...api(), [PREVIEW]: { body: PLAN } });
  const { user } = openApp("/p/web/cases/import", LEO);
  await choose(user);
  await heading("Columns and values");
  handlers[PREVIEW] = apiError(422, message, [{ field: "content", message }]);
  await user.selectOptions(screen.getByLabelText("Owner"), "action");
  await user.click(button("Preview"));
  expect(await screen.findByRole("alert")).toHaveTextContent(message);
  expect(screen.getByLabelText("Owner")).toHaveValue("action");
});

test("choosing nothing in the file dialog changes nothing", async () => {
  const { calls } = fakeApi(api());
  openApp("/p/web/cases/import", LEO);
  fireEvent.change(await screen.findByLabelText("File"), { target: { files: [] } });
  expect(sent(calls, PREVIEW)).toEqual([]);
});
