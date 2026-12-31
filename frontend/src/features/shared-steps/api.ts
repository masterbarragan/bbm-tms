import {
  infiniteQueryOptions,
  queryOptions,
  useQueryClient,
  type InfiniteData,
} from "@tanstack/react-query";
import { request } from "../../lib/api";
import { projectKey, useProject, type Project } from "../../lib/projects";
import { queueKey, type Step } from "../cases/api";

export interface SharedStepSummary {
  id: number;
  name: string;
  step_count: number;
  /** Archived test cases count too. */
  case_count: number;
  is_archived: boolean;
  /** Sent with an update, to notice two people editing at once. */
  revision: number;
  created_by: string;
  created_at: string;
  updated_by: string;
  updated_at: string;
}

export interface SharedStep extends SharedStepSummary {
  steps: Step[];
  /** By any version of a case, also an old one. Then it cannot be deleted. */
  was_used: boolean;
}

export interface UsingCase {
  key: string;
  title: string;
  is_archived: boolean;
}

export interface PageOf<T> {
  items: T[];
  total: number;
  next_cursor: string | null;
}

/** The server has the same limits. */
export const NAME_LENGTH = 200;
export const STEPS_IN_SHARED = 50;
const PAGE_SIZE = 50;

export const sharedUrl = (project: Project, id?: number | string) =>
  `/api/v1/projects/${project.id}/shared-steps${id === undefined ? "" : `/${encodeURIComponent(id)}`}`;

const listKey = (project: Project) => projectKey(project, "shared-steps");
const sharedKey = (project: Project, id: number | string) =>
  projectKey(project, "shared-step", String(id));

export const loadShared = (project: Project, id: number | string, signal?: AbortSignal) =>
  request<SharedStep>(sharedUrl(project, id), { signal });

export const sharedQuery = (project: Project, id: number | string) =>
  queryOptions({
    queryKey: sharedKey(project, id),
    queryFn: ({ signal }) => loadShared(project, id, signal),
  });

const next = (page: PageOf<unknown>) => page.next_cursor;

export const libraryQuery = (project: Project, archived: boolean, q: string) =>
  infiniteQueryOptions({
    queryKey: [...listKey(project), archived, q],
    queryFn: ({ signal, pageParam }) => {
      const query = new URLSearchParams({ archived: String(archived), limit: String(PAGE_SIZE) });
      if (q) query.set("q", q);
      if (pageParam) query.set("cursor", pageParam);
      return request<PageOf<SharedStepSummary>>(`${sharedUrl(project)}?${query.toString()}`, { signal });
    },
    initialPageParam: null as string | null,
    getNextPageParam: next,
  });

export const usingCasesQuery = (project: Project, id: number) =>
  infiniteQueryOptions({
    queryKey: [...sharedKey(project, id), "cases"],
    queryFn: ({ signal, pageParam }) => {
      const query = new URLSearchParams({ limit: String(PAGE_SIZE) });
      if (pageParam) query.set("cursor", pageParam);
      return request<PageOf<UsingCase>>(`${sharedUrl(project, id)}/cases?${query.toString()}`, { signal });
    },
    initialPageParam: null as string | null,
    getNextPageParam: next,
    // It would load every page again that "Load more" has brought so far.
    refetchOnWindowFocus: false,
  });

/** Everything that was loaded, each once: what changed between two pages can be in both. */
export const allItems = <T>(data: InfiniteData<PageOf<T>> | undefined, id: (item: T) => unknown) => [
  ...new Map(data?.pages.flatMap((page) => page.items).map((item) => [id(item), item])).values(),
];

/** Shows a finished change at once. Reloading goes on in the background. */
export function useUpdateSharedSteps() {
  const project = useProject();
  const queryClient = useQueryClient();
  /** The library loads again when it is opened: one came, went, moved or has another name. */
  const forgetLists = () => queryClient.removeQueries({ queryKey: listKey(project) });
  return {
    changed(saved: SharedStep) {
      queryClient.setQueryData(sharedQuery(project, saved.id).queryKey, saved);
      forgetLists();
      // Cases show its name, and an edit gives them a new version.
      for (const name of ["shared-step", "case", "case-list"]) {
        void queryClient.invalidateQueries({ queryKey: projectKey(project, name) });
      }
      void queryClient.invalidateQueries({ queryKey: queueKey(project) });
    },
    forgetLists,
    /** Call it once no page of the shared step is open. */
    forget: (id: number) => queryClient.removeQueries({ queryKey: sharedKey(project, id) }),
    /** For a deleted one: an open page keeps what it shows until it is left. */
    forgetClosed: (id: number) =>
      queryClient.removeQueries({ queryKey: sharedKey(project, id), type: "inactive" }),
    reload: (id: number) =>
      void queryClient.invalidateQueries({ queryKey: sharedKey(project, id) }),
  };
}
