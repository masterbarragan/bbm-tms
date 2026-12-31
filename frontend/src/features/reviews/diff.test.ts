import { expect, test } from "vitest";
import type { CaseStep } from "../cases/api";
import { Budget, diffSteps, diffText, diffVersions } from "./diff";

const show = (before: string, after: string) =>
  diffText(before, after)
    .map(({ mark, text }) => ({ same: text, removed: `[-${text}]`, added: `[+${text}]` })[mark])
    .join("");
const step = (action: string, expected = "") => ({ action, data: "", expected });
const marks = (before: CaseStep[], after: CaseStep[]) =>
  diffSteps(before, after).map(
    ({ mark, before: was, after: is }) => `${mark} ${was?.number ?? "-"}>${is?.number ?? "-"}`,
  );

test.each([
  ["Pay now", "Pay now", "Pay now"],
  ["Pay the total now", "Pay the whole total now", "Pay the [+whole ]total now"],
  ["", "New", "[+New]"],
  ["Old", "", "[-Old]"],
  ["Open the big red door", "Open the small blue door", "Open the [-big red][+small blue] door"],
  ["Select Cancel", "Choose a reason and confirm", "[-Select Cancel][+Choose a reason and confirm]"],
  ["El precio está aquí", "El precio estará aquí", "El precio [-está][+estará] aquí"],
])("the words of %j and %j are lined up", (before, after, expected) => {
  expect(show(before, after)).toBe(expected);
});

test("nothing is lost, whatever the texts are", () => {
  const before = "One, two  three.\nFour (five) six";
  const after = "One two three!\n\nFour five six seven";
  const pieces = diffText(before, after);
  const without = (mark: string) =>
    pieces.filter((piece) => piece.mark !== mark).map(({ text }) => text).join("");
  expect(without("added")).toBe(before);
  expect(without("removed")).toBe(after);
});

test("very long texts are shown whole instead of freezing the page", () => {
  const long = (word: string) => `${word} and `.repeat(5000);
  expect(diffText(long("one"), long("two")).map(({ mark }) => mark)).toEqual(["removed", "added"]);
});

test("steps are added, removed and changed, and the others keep their place", () => {
  const [a, b, c] = [step("Open the cart"), step("Select Pay now"), step("Look at the email")];
  expect(marks([a, b, c], [a, b, c])).toEqual(["same 1>1", "same 2>2", "same 3>3"]);
  expect(marks([a, b, c], [a, step("Add a coupon"), b, c])).toEqual([
    "same 1>1",
    "added ->2",
    "same 2>3",
    "same 3>4",
  ]);
  expect(marks([a, b, c], [a, c])).toEqual(["same 1>1", "removed 2>-", "same 3>2"]);
  expect(marks([a, b, c], [a, step("Select Pay later"), c])).toEqual([
    "same 1>1",
    "changed 2>2",
    "same 3>3",
  ]);
});

test("steps inside shared steps are compared one by one", () => {
  const shared = (...steps: ReturnType<typeof step>[]): CaseStep => ({
    shared_step_id: 7,
    name: "Sign in",
    steps,
  });
  const [open, enter, pay] = [step("Open the shop"), step("Enter the password"), step("Pay")];
  expect(
    marks([shared(open, enter), pay], [shared(open, step("Enter the new password")), pay]),
  ).toEqual(["same 1>1", "changed 2>2", "same 3>3"]);
  // The same words, but no longer from the library.
  expect(marks([shared(open), pay], [open, pay])).toEqual(["changed 1>1", "same 2>2"]);
});

/** Repeats the words up to the length that a field may have. */
const fill = (words: string[], length: number) =>
  Array.from({ length }, (_, index) => words[index % words.length]).join(" ").slice(0, length);
const longest = (text: (step: number) => string) => ({
  title: "Longest",
  preconditions: fill(["a", "b", text(0).slice(0, 1)], 5000),
  steps: Array.from({ length: 100 }, (_, index) => ({
    action: text(index),
    data: text(index + 100),
    expected: text(index + 200),
  })),
});
const numbered = (seed: number) =>
  Array.from({ length: 700 }, (_, index) => ((index * seed) % 97).toString(36)).join(" ").slice(0, 2000);

test.each<[string, (step: number) => string, (step: number) => string]>([
  ["repeated words", () => fill(["a", "b"], 2000), () => fill(["b", "c", "a"], 2000)],
  ["one word in three", (i) => numbered(i + 5), (i) => numbered(i + 5).replace(/(\S+ \S+) \S+/g, "$1 x")],
  ["other steps with the same words", (i) => numbered(i + 5), (i) => numbered((i + 7) * 1000 + 3)],
  ["only signs", () => fill([".", ","], 2000), () => fill([",", ";", "."], 2000)],
  ["one word at each end", (i) => numbered(i + 5), (i) => `x ${numbered(i + 5).slice(4, 1990)} y`],
])("the longest cases are compared without freezing the page: %s", (_, before, after) => {
  const [a, b] = [longest(before), longest(after)];
  const start = performance.now();
  const { steps, isShort } = diffVersions(a, b);
  // Far less on its own, but the tests run side by side.
  expect(performance.now() - start).toBeLessThan(1500);
  expect(isShort).toBe(true);
  // What the page has to draw is limited too.
  const pieces = steps.flatMap((step) => (step.pieces ? Object.values(step.pieces).flat() : []));
  expect(pieces.length).toBeLessThan(4000);
  // And it is still the text of both.
  for (const { before: was, after: is, pieces: marked } of steps) {
    if (!was || !is || !marked) continue;
    const without = (mark: string) =>
      marked.action.filter((piece) => piece.mark !== mark).map(({ text }) => text).join("");
    expect(without("added")).toBe(was.action);
    expect(without("removed")).toBe(is.action);
  }
});

test("a small change in a long text is marked by words", () => {
  const budget = new Budget();
  const before = numbered(5);
  const pieces = diffText(before, before.replace(" ", " new "), budget);
  expect(pieces.filter(({ mark }) => mark !== "same")).toHaveLength(1);
  expect(budget.isShort).toBe(false);
});
