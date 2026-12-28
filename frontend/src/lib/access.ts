import type { QueryClient } from "@tanstack/react-query";
import { setNotice } from "./notice";
import { projectsQuery, type Project } from "./projects";
import { ROLE_LABELS } from "./roles";

const PROJECTS_KEY = projectsQuery.queryKey[0];

/**
 * Notices when someone else changed what the user may do: a freshly loaded list
 * of projects differs from the last one. Then it tells the user and reloads
 * what is on screen for those projects.
 *
 * It acts on a difference, never on a refusal as such, so a reload that is
 * refused again cannot start another one.
 */
export function watchAccess(client: QueryClient) {
  let known: Project[] | undefined;
  client.getQueryCache().subscribe((event) => {
    if (event.query.queryKey[0] !== PROJECTS_KEY) return;
    if (event.type === "removed") known = undefined;
    if (event.type !== "updated" || event.action.type !== "success") return;

    const before = known ?? [];
    const now = event.query.state.data as Project[];
    known = now;
    // Set by our own code, after a change this user made and confirmed.
    if (event.action.manual) return;

    const messages = before.flatMap((old) => {
      const project = now.find((item) => item.id === old.id);
      if (project?.role === old.role) return [];
      void client.invalidateQueries({ queryKey: ["project", old.id] });
      return project
        ? `Your role in ${project.name} changed from ${ROLE_LABELS[old.role]} to ${ROLE_LABELS[project.role]}. This page now shows what you can do.`
        : `You are no longer a member of ${old.name}.`;
    });
    if (messages.length > 0) setNotice(messages.join(" "));
  });
}
