import { queryOptions, useQueryClient, type InfiniteData } from "@tanstack/react-query";
import { ApiError, request } from "../../lib/api";
import { projectKey, useProject, type Project } from "../../lib/projects";
import { tagsQuery } from "../tags/api";

export const PRIORITY_LABELS = { low: "Low", medium: "Medium", high: "High", critical: "Critical" };
export const KIND_LABELS = { manual: "Manual", automated: "Automated" };
export const STATUS_LABELS = { draft: "Draft", active: "Active" };

/** What a new version does not keep: only the latest value is stored. */
export const DETAILS = ["priority", "kind", "status", "tags"] as const;
export type Detail = (typeof DETAILS)[number];

export function detailLabel(item: Pick<CaseSummary, Detail>, name: Detail) {
  if (name === "tags") return [...item.tags].sort().join(", ") || "none";
  if (name === "priority") return PRIORITY_LABELS[item.priority];
  return name === "kind" ? KIND_LABELS[item.kind] : STATUS_LABELS[item.status];
}

/** The order of the tags says nothing. */
export const isSameDetail = (
  a: Pick<CaseSummary, Detail>,
  b: Pick<CaseSummary, Detail>,
  name: Detail,
) => detailLabel(a, name) === detailLabel(b, name);

export interface Step {
  action: string;
  data: string;
  expected: string;
}

/** Steps from the library of shared steps, with their text as this version has it. */
export interface SharedSteps {
  shared_step_id: number;
  /** The name it has now, also in an old version. */
  name: string;
  steps: Step[];
}

/** One entry in the steps of a case. */
export type CaseStep = Step | SharedSteps;

export const isShared = <T extends SharedSteps>(entry: Step | T): entry is T =>
  "shared_step_id" in entry;

/** The numbers of the first and the last step of each entry. Every step counts, also shared ones. */
export function withNumbers<T extends CaseStep>(entries: T[]) {
  let last = 0;
  return entries.map((entry) => {
    const first = last + 1;
    last += isShared(entry) ? entry.steps.length : 1;
    return { entry, first, last };
  });
}

/** Such as "step 2" or "steps 2 to 4". */
export const stepNumbers = ({ first, last }: { first: number; last: number }) =>
  first === last ? `step ${first}` : `steps ${first} to ${last}`;

export const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

export interface CaseSummary {
  key: string;
  title: string;
  priority: keyof typeof PRIORITY_LABELS;
  kind: keyof typeof KIND_LABELS;
  status: keyof typeof STATUS_LABELS;
  tags: string[];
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

export interface CaseReview {
  /** `approved` is always about the current version. */
  status: "none" | "pending" | "changes_requested" | "approved";
  /** The last approved version. The case may have changed since. */
  approved_version: number | null;
  approved_by: string | null;
  approved_at: string | null;
  /** The approver also saved that version. */
  approved_by_author: boolean;
  /** This and the next one only while it is waiting. */
  submitted_by: string | null;
  submitted_at: string | null;
  /** Something is in its reviews, even if only a comment. It can no longer be deleted. */
  has_history: boolean;
}

export interface TestCase extends CaseSummary {
  preconditions: string;
  steps: CaseStep[];
  review: CaseReview;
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
  steps: CaseStep[];
}

/** The case is not there. A 404 can also be about the project, or come from a gateway. */
export const isDeleted = (error: unknown) =>
  error instanceof ApiError && error.code === "case_not_found";

/** The key in the address may be in small letters. */
export const casesUrl = (project: Project, key?: string) =>
  `/api/v1/projects/${project.id}/test-cases${key ? `/${encodeURIComponent(key.toUpperCase())}` : ""}`;

export const listKey = (project: Project) => projectKey(project, "case-list");
export const caseKey = (project: Project, key: string) =>
  projectKey(project, "case", key.toUpperCase());

/** The cases that wait for a review. What changes a case can change them too. */
export const queueKey = (project: Project) => projectKey(project, "review-queue");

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

/** With `createdAt`, text of a deleted case is never taken for that of a new one with its key. */
export const versionQuery = (
  project: Project,
  key: string,
  version: string,
  createdAt?: string,
) =>
  queryOptions({
    queryKey: [...caseKey(project, key), "versions", version, createdAt],
    queryFn: ({ signal }) =>
      request<Version>(`${casesUrl(project, key)}/versions/${version}`, { signal }),
  });

/** Shows a finished change at once. Reloading goes on in the background. */
export function useUpdateCases() {
  const project = useProject();
  const queryClient = useQueryClient();
  /**
   * They say in which cases they are used. Those on no open page are dropped, so that
   * opening one shows that it loads and not an old number.
   */
  const reloadShared = () => {
    for (const name of ["shared-steps", "shared-step"]) {
      const queryKey = projectKey(project, name);
      queryClient.removeQueries({ queryKey, type: "inactive" });
      void queryClient.invalidateQueries({ queryKey });
    }
  };
  const show = (saved: TestCase) => {
    queryClient.setQueryData(caseQuery(project, saved.key).queryKey, saved);
    void queryClient.invalidateQueries({ queryKey: caseKey(project, saved.key) });
    // It may have brought a new one, and the numbers of cases change.
    void queryClient.invalidateQueries({ queryKey: tagsQuery(project).queryKey });
    void queryClient.invalidateQueries({ queryKey: queueKey(project) });
    reloadShared();
  };
  /** The lists load again when they are opened: a case came, went or moved. */
  const forgetLists = () => queryClient.removeQueries({ queryKey: listKey(project) });
  const reloadAll = () => {
    for (const name of ["case-list", "case", "tags"]) {
      void queryClient.invalidateQueries({ queryKey: projectKey(project, name) });
    }
  };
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
    /** Many cases at once. */
    tagged(keys: string[], add: string[], remove: string[]) {
      const changed = new Set(keys);
      const tagsAfter = (tags: string[]) =>
        [...new Set([...tags, ...add])].filter((tag) => !remove.includes(tag)).sort();
      queryClient.setQueriesData<InfiniteData<CaseList>>(
        { queryKey: listKey(project) },
        (list) =>
          list && {
            ...list,
            pages: list.pages.map((page) => ({
              ...page,
              items: page.items.map((item) =>
                changed.has(item.key) ? { ...item, tags: tagsAfter(item.tags) } : item,
              ),
            })),
          },
      );
      reloadAll();
    },
    /** After an import. Any of them may have changed. */
    imported() {
      forgetLists();
      void queryClient.invalidateQueries({ queryKey: projectKey(project) });
    },
    /** When what is on screen may be out of date. */
    reloadAll,
    /** For a case that is new, archived or restored. */
    moved(saved: TestCase) {
      show(saved);
      forgetLists();
    },
    forgetLists,
    /** For a deleted case, once no page of it is open. */
    forgetCase(key: string) {
      queryClient.removeQueries({ queryKey: caseKey(project, key) });
      reloadShared();
    },
    reload: (key: string) =>
      void queryClient.invalidateQueries({ queryKey: caseKey(project, key) }),
  };
}
