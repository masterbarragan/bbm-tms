import type { TestCase } from "../cases/api";

/** Why nobody can comment on what was read. */
export function whyClosed(item: TestCase, isGone: boolean, isOther: boolean) {
  if (isGone) return `${item.key} was deleted.`;
  if (isOther) return `${item.key} was deleted, and is now another test case.`;
  if (item.is_archived) return `${item.key} is archived.`;
  return undefined;
}
