import { queryOptions } from "@tanstack/react-query";
import { request } from "../../lib/api";
import { projectKey, type Project } from "../../lib/projects";

export interface Tag {
  id: number;
  name: string;
  /** Archived test cases count too. */
  case_count: number;
}

/** The server has the same limits. */
export const TAG_LENGTH = 50;
export const TAGS_PER_CASE = 20;

export const tagsUrl = (project: Project, id?: number) =>
  `/api/v1/projects/${project.id}/tags${id === undefined ? "" : `/${id}`}`;

export const tagsQuery = (project: Project) =>
  queryOptions({
    queryKey: projectKey(project, "tags"),
    queryFn: ({ signal }) => request<Tag[]>(tagsUrl(project), { signal }),
  });

/** How the server writes a tag. */
export const cleanTag = (text: string) =>
  text.trim().replace(/\s+/g, " ").toLowerCase().normalize("NFC");

/** The chosen tags, and the ones in `text`, with commas between them. Each only once. */
export const withTyped = (tags: string[], text: string) => [
  ...new Set([...tags, ...text.split(",").map(cleanTag).filter(Boolean)]),
];

/** The list with the cases that have a tag. */
export const taggedCases = (project: Project, tag: string) =>
  `/p/${project.slug}/cases?${new URLSearchParams({ tag }).toString()}`;
