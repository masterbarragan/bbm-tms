/**
 * Spread these on a TextField. `data-format` is what the field says when its
 * text does not match the pattern.
 */
export const SLUG_FORMAT = {
  pattern: "[a-z0-9]+(-[a-z0-9]+)*",
  "data-format": "Use small letters, numbers and single hyphens, such as web-shop.",
};

/** The same rule as CaseKey in the backend. Spaces around it are dropped there. */
export const CASE_KEY_FORMAT = {
  pattern: String.raw`\s*[A-Za-z][A-Za-z0-9\-]*-[A-Za-z0-9\-]*[0-9]\s*`,
  "data-format":
    "Use letters, numbers and hyphens. Start with a letter, include a hyphen and end with a number, such as TC-1 or SHOP-T101.",
};

export const formatDateTime = (value: string) =>
  new Date(value).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });

/** The longest text to search for. The server takes no more. */
export const SEARCH_LIMIT = 200;

/** Such as "1 case" and "2,000 cases". */
export const countOf = (number: number, one: string) =>
  `${number.toLocaleString("en")} ${one}${number === 1 ? "" : "s"}`;
