import { queryOptions, useQueryClient, type InfiniteData } from "@tanstack/react-query";
import { request } from "../../lib/api";
import { projectKey, useProject, type Project } from "../../lib/projects";

export const PRIORITY_LABELS = { low: "Low", medium: "Medium", high: "High", critical: "Critical" };
export const KIND_LABELS = { manual: "Manual", automated: "Automated" };
export const STATUS_LABELS = { draft: "Draft", active: "Active" };

/** What a new version does not keep: only the latest value is stored. */
export const DETAILS = ["priority", "kind", "status"] as const;
export type Detail = (typeof DETAILS)[number];

export function detailLabel(item: Pick<CaseSummary, Detail>, name: Detail) {
  if (name === "priority") return PRIORITY_LABELS[item.priority];
  return name === "kind" ? KIND_LABELS[item.kind] : STATUS_LABELS[item.status];
}

export interface Step {
  action: string;
  data: string;
  expected: string;
}

export interface CaseSummary {
  key: string;
  title: string;
  priority: keyof typeof PRIORITY_LABELS;
  kind: keyof typeof KIND_LABELS;
  status: keyof typeof STATUS_LABELS;
  is_archived: boolean;
  /** Counts changes to the content. People see this one. */
  version: number;
  /** Counts every change. Sent with an update, to notice two people editing at once. */
  revision: number;
  created_by: string;
  created_at: string;
  updated_by: string;
  updated_at: string;
}

export interface TestCase extends CaseSummary {
  preconditions: string;
  steps: Step[];
}

export interface CaseList {
  items: CaseSummary[];
  total: number;
  next_cursor: string | null;
}

export interface VersionSummary {
  version: number;
  title: string;
  created_by: string;
  created_at: string;
}

export interface Version extends VersionSummary {
  preconditions: string;
  steps: Step[];
}

/** The key in the address may be in small letters. */
export const casesUrl = (project: Project, key?: string) =>
  `/api/v1/projects/${project.id}/test-cases${key ? `/${encodeURIComponent(key.toUpperCase())}` : ""}`;

export const listKey = (project: Project) => projectKey(project, "case-list");
export const caseKey = (project: Project, key: string) =>
  projectKey(project, "case", key.toUpperCase());

export const loadCase = (project: Project, key: string, signal?: AbortSignal) =>
  request<TestCase>(casesUrl(project, key), { signal });

export const caseQuery = (project: Project, key: string) =>
  queryOptions({
    queryKey: caseKey(project, key),
    queryFn: ({ signal }) => loadCase(project, key, signal),
  });

export const versionsQuery = (project: Project, key: string) =>
  queryOptions({
    queryKey: [...caseKey(project, key), "versions"],
    queryFn: ({ signal }) =>
      request<VersionSummary[]>(`${casesUrl(project, key)}/versions`, { signal }),
  });

export const versionQuery = (project: Project, key: string, version: string) =>
  queryOptions({
    queryKey: [...caseKey(project, key), "versions", version],
    queryFn: ({ signal }) =>
      request<Version>(`${casesUrl(project, key)}/versions/${version}`, { signal }),
  });

/** Shows a finished change at once. Reloading goes on in the background. */
export function useUpdateCases() {
  const project = useProject();
  const queryClient = useQueryClient();
  const show = (saved: TestCase) => {
    queryClient.setQueryData(caseQuery(project, saved.key).queryKey, saved);
    void queryClient.invalidateQueries({ queryKey: caseKey(project, saved.key) });
  };
  /** The lists load again when they are opened: a case came, went or moved. */
  const forgetLists = () => queryClient.removeQueries({ queryKey: listKey(project) });
  return {
    changed(saved: TestCase) {
      show(saved);
      queryClient.setQueriesData<InfiniteData<CaseList>>(
        { queryKey: listKey(project) },
        (list) =>
          list && {
            ...list,
            pages: list.pages.map((page) => ({
              ...page,
              items: page.items.map((item) => (item.key === saved.key ? saved : item)),
            })),
          },
      );
      void queryClient.invalidateQueries({ queryKey: listKey(project) });
    },
    /** For a case that is new, archived or restored. */
    moved(saved: TestCase) {
      show(saved);
      forgetLists();
    },
    forgetLists,
    /** Call it once no page of the case is open. */
    forgetCase: (key: string) => queryClient.removeQueries({ queryKey: caseKey(project, key) }),
    reload: (key: string) =>
      void queryClient.invalidateQueries({ queryKey: caseKey(project, key) }),
  };
}
