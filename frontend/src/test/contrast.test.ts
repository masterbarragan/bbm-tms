import { readFileSync } from "node:fs";
import { expect, test } from "vitest";

const css = readFileSync("src/styles.css", "utf8");

function luminance(name: string) {
  const hex = name.startsWith("#") ? name : new RegExp(`--${name}: (#[0-9a-f]{6})`).exec(css)?.[1];
  if (!hex) throw new Error(`No colour called ${name}`);
  const [r = 0, g = 0, b = 0] = [1, 3, 5]
    .map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string) {
  const [low = 0, high = 0] = [luminance(a), luminance(b)].sort((x, y) => x - y);
  return (high + 0.05) / (low + 0.05);
}

test.each([
  ["ink", "paper"],
  ["ink", "wash"],
  ["ink", "notice"],
  ["ink", "added"],
  ["ink", "removed"],
  ["ink-soft", "paper"],
  ["ink-soft", "wash"],
  ["brand", "paper"],
  ["brand", "wash"],
  ["brand-dark", "notice"],
  ["danger", "paper"],
  ["danger", "wash"],
  ["#ffffff", "brand"],
  ["#ffffff", "danger"],
])("text in %s on %s meets AA", (text, background) => {
  expect(contrast(text, background)).toBeGreaterThanOrEqual(4.5);
});

test.each(["paper", "wash"])("control outlines on %s meet AA", (background) => {
  expect(contrast("line-strong", background)).toBeGreaterThanOrEqual(3);
});
