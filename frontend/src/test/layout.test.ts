/**
 * jsdom does not lay out pages, so these only guard the rules. What they do was
 * measured in a browser at 1024, 375 and 320 px.
 */
import { readFileSync } from "node:fs";
import { expect, test } from "vitest";

const css = readFileSync("src/styles.css", "utf8").replace(/\/\*[\s\S]*?\*\//g, "");

/** What all rules with this selector say about a property. */
function values(selector: string, property: string) {
  return [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)]
    .filter(([, selectors]) => selectors?.split(/,(?![^(]*\))/).some((one) => one.trim() === selector))
    .flatMap(([, , body]) => body?.split(";") ?? [])
    .map((line) => line.split(":").map((part) => part.trim()))
    .filter(([name]) => name === property)
    .map(([, value]) => value);
}

test.each([".tag", "dialog", ".page-notice", ".conflict", ".plain-text"])(
  "a long word in %s never widens the page",
  (selector) => expect(values(selector, "overflow-wrap")).toEqual(["anywhere"]),
);

test("a long word in the name of a shared step never widens the page of a case", () => {
  const parts = ".shared-group :is(h3, legend, .hint)";
  expect(values(parts, "overflow-wrap")).toEqual(["anywhere"]);
});

test.each(["button", ".button", "legend", "label", "th"])(
  "the words of %s never break, also inside those",
  (selector) => expect(values(selector, "overflow-wrap")).toEqual(["break-word"]),
);

test("what has the keyboard focus scrolls out from under the bar of the selection", () => {
  const margin = (bar: string) => {
    const selector = `main:has(> ${bar}) :is(a, button, input, select):not(.bulk-bar *)`;
    return Number.parseFloat(values(selector, "scroll-margin-bottom")[0] ?? "0") * 15; // One rem is 15 px.
  };
  // The bar is up to 182 px high on a phone, or 241 px with a reason that names five cases.
  // It sits 8 px above the edge, and the outline of the focus takes 5 px.
  expect(margin(".bulk-bar")).toBeGreaterThan(182 + 13);
  expect(margin(".bulk-bar .form-error")).toBeGreaterThan(241 + 13);
});

test("a tags field never reaches under its button", () => {
  expect(values(".tag-entry input", "width")).toEqual(["100%"]);
});

test("the list of cases fits next to the menu at 1024 px", () => {
  const width = (selector: string, property: string) =>
    Number.parseFloat(values(selector, property)[0] ?? "Infinity");
  expect(width(".case-table :is(th, td):not(.check)", "padding-inline")).toBeLessThanOrEqual(0.5);
  const columns = [".case-title", "td .tags", ".last-change"].map((column) => width(column, "min-width"));
  expect(columns.reduce((sum, column) => sum + column)).toBeLessThanOrEqual(22.25);
});

test("the search in the dialog for shared steps never sticks out of it on a phone", () => {
  expect(values(".insert-shared input", "width")).toEqual(["100%"]);
});
