import { queryOptions, useQuery } from "@tanstack/react-query";
import { useOutletContext } from "react-router";
import { request } from "./api";
import type { Role } from "./roles";

export interface Project {
  id: number;
  name: string;
  slug: string;
  /** The signed-in user's role in the project. */
  role: Role;
}

export const projectsQuery = queryOptions({
  queryKey: ["projects"],
  queryFn: ({ signal }) => request<Project[]>("/api/v1/projects", { signal }),
});

export const useProjects = () => useQuery(projectsQuery);

/** The current project, for any page under /p/:projectSlug. */
export const useProject = () => useOutletContext<Project>();

/** Start every project query key with this, so projects never share cached data. */
export const projectKey = (project: Project, ...rest: unknown[]) => ["project", project.id, ...rest];

const LAST_KEY = "tms.last-project";
export const rememberProject = (slug: string) => localStorage.setItem(LAST_KEY, slug);
export const lastProject = () => localStorage.getItem(LAST_KEY);
