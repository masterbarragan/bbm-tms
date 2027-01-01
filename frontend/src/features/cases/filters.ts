import { SEARCH_LIMIT } from "../../lib/formats";
import type { Project } from "../../lib/projects";
import { withTyped } from "../tags/api";
import { KIND_LABELS, PRIORITY_LABELS, STATUS_LABELS, casesUrl } from "./api";

export const SORT_LABELS = {
  newest: "Newest",
  updated: "Last change",
  title: "Title",
  priority: "Priority",
};

/** The lists of values that narrow the cases. */
export const CHOICES = {
  priority: PRIORITY_LABELS,
  kind: KIND_LABELS,
  status: STATUS_LABELS,
};
export type Choice = keyof typeof CHOICES;

export interface Filters extends Record<Choice, string[]> {
  q: string;
  tags: string[];
  match: "all" | "any";
  /** Empty for the usual order: best match with words, newest first without. */
  sort: keyof typeof SORT_LABELS | "";
  archived: boolean;
}

/** What the address says. Anything it cannot mean is left out, so an old link still works. */
export function readFilters(address: URLSearchParams): Filters {
  const choice = (name: Choice) =>
    Object.keys(CHOICES[name]).filter((value) => address.getAll(name).includes(value));
  const q = (address.get("q") ?? "").trim().slice(0, SEARCH_LIMIT);
  const sort = address.get("sort") ?? "";
  const isUsual = !Object.hasOwn(SORT_LABELS, sort) || (sort === "newest" && !q);
  return {
    q,
    tags: withTyped([], address.getAll("tag").join(",")),
    match: address.get("match") === "any" ? "any" : "all",
    priority: choice("priority"),
    kind: choice("kind"),
    status: choice("status"),
    sort: isUsual ? "" : (sort as Filters["sort"]),
    archived: address.get("view") === "archived",
  };
}

/** The same filters always give the same address. */
export function writeFilters(filters: Filters): string {
  const address = new URLSearchParams();
  if (filters.q) address.set("q", filters.q);
  for (const tag of filters.tags) address.append("tag", tag);
  if (filters.match === "any" && filters.tags.length > 1) address.set("match", "any");
  for (const name of ["priority", "kind", "status"] as const) {
    for (const value of filters[name]) address.append(name, value);
  }
  if (filters.sort) address.set("sort", filters.sort);
  if (filters.archived) address.set("view", "archived");
  return address.toString();
}

/** How many values are chosen in the panel. */
export const countChosen = ({ tags, priority, kind, status }: Filters) =>
  tags.length + priority.length + kind.length + status.length;

/** What the server needs to know to find the same cases. */
export function searchQuery(filters: Filters, more: Record<string, string>) {
  const query = new URLSearchParams({ archived: String(filters.archived), ...more });
  if (filters.q) query.set("q", filters.q);
  for (const tag of filters.tags) query.append("tags", tag);
  if (filters.match === "any") query.set("tag_match", "any");
  for (const name of ["priority", "kind", "status"] as const) {
    for (const value of filters[name]) query.append(name, value);
  }
  if (filters.sort) query.set("sort", filters.sort);
  return query;
}

export function searchUrl(project: Project, filters: Filters, limit: number, cursor?: string | null) {
  const query = searchQuery(filters, { limit: String(limit) });
  if (cursor) query.set("cursor", cursor);
  return `${casesUrl(project)}/search?${query.toString()}`;
}
