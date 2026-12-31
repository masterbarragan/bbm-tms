import type { ComponentType } from "react";
import type { RouteObject } from "react-router";
import type { Project } from "../lib/projects";
import type { Role } from "../lib/roles";

export interface NavItem {
  label: string;
  /** Relative to the project for `project` items, absolute for `global` ones. */
  to: string;
  /** Lower comes first. */
  order: number;
  /** Lowest project role that sees the item. The server still checks. */
  role?: Role;
  superadmin?: boolean;
  /**
   * Behind the label of a project item, such as a number. Like `projectBar` it is outside
   * the page. It is always on screen, so it loads its data on every page of the project.
   */
  Badge?: ComponentType<{ project: Project }>;
}

/**
 * What a feature adds to the app. Each `src/features/<name>/feature.tsx` has
 * one as its default export and is picked up automatically (see registry.ts).
 */
export interface Feature {
  /** Pages under /p/:projectSlug. They can call useProject(). */
  projectRoutes?: RouteObject[];
  projectNav?: NavItem[];
  /** For the top bar of every project page. It is outside the page, so useProject() fails there. */
  projectBar?: ComponentType<{ project: Project }>;
  /** Pages inside the shell that do not belong to a project. */
  globalRoutes?: RouteObject[];
  globalNav?: NavItem[];
  /** Pages without the shell or a sign-in. */
  publicRoutes?: RouteObject[];
}
