import {
  infiniteQueryOptions,
  queryOptions,
  useInfiniteQuery,
  useQueryClient,
  type InfiniteData,
  type QueryClient,
} from "@tanstack/react-query";
import { request } from "../../lib/api";
import { useProject, type Project } from "../../lib/projects";
import {
  caseKey,
  caseQuery,
  casesUrl,
  queueKey,
  type CaseReview,
  type CaseSummary,
  type TestCase,
} from "../cases/api";
import { allItems, type PageOf } from "../shared-steps/api";

/** The server has the same limit. */
export const COMMENT_LENGTH = 2000;

export type Decision = "comment" | "request_changes" | "approve";

/** One thing that happened in the review of a case. It never changes. */
export interface Review {
  id: number;
  version: number;
  action: "submitted" | "commented" | "changes_requested" | "approved" | "withdrawn";
  comment: string;
  /** The same person or token saved this version. */
  by_author: boolean;
  created_by: string;
  created_at: string;
}

export interface WaitingCase extends Pick<CaseSummary, "key" | "title" | "priority" | "version"> {
  approved_version: number | null;
  submitted_by: string;
  submitted_at: string;
}

const PAGE_SIZE = 50;

const loadQueue = (project: Project, limit: number, cursor: string | null, signal: AbortSignal) => {
  const query = new URLSearchParams({ limit: String(limit) });
  if (cursor) query.set("cursor", cursor);
  return request<PageOf<WaitingCase>>(
    `/api/v1/projects/${project.id}/reviews/queue?${query.toString()}`,
    { signal },
  );
};

// Both are under `queueKey`, so whatever changes the queue reloads the number too.
const listKey = (project: Project) => [...queueKey(project), "list"];
const countKey = (project: Project) => [...queueKey(project), "count"];

/** How many cases wait. The menu shows it on every page, so it asks for as little as it can. */
export const waitingCountQuery = (project: Project) =>
  queryOptions({
    queryKey: countKey(project),
    queryFn: async ({ client, signal }) => {
      const asked = Date.now();
      const { total } = await loadQueue(project, 1, null, signal);
      // The queue may have answered meanwhile, and then this is the older number.
      const { queryKey } = queueQuery(project);
      const isOld = (client.getQueryState(queryKey)?.dataUpdatedAt ?? 0) > asked;
      return (isOld ? client.getQueryData(queryKey)?.pages.at(-1)?.total : undefined) ?? total;
    },
    refetchOnWindowFocus: false,
  });

/** Longest waiting first. */
export const queueQuery = (project: Project) =>
  infiniteQueryOptions({
    queryKey: listKey(project),
    queryFn: async ({ client, signal, pageParam }) => {
      const page = await loadQueue(project, PAGE_SIZE, pageParam, signal);
      // The menu never says anything else than the list next to it.
      client.setQueryData(countKey(project), page.total);
      return page;
    },
    initialPageParam: null as string | null,
    getNextPageParam: (page) => page.next_cursor,
    // `askQueue` does it.
    refetchOnWindowFocus: false,
  });

/**
 * Asks again how many cases wait, because others submit and decide too. If the queue is on
 * screen it loads that, which brings the number along. But not when "Load more" has brought
 * more pages, because all of them would load again.
 */
export function askQueue(client: QueryClient, project: Project) {
  const { queryKey } = queueQuery(project);
  const isOpen = client.getQueryCache().find({ queryKey, exact: true })?.isActive();
  const pages = client.getQueryData(queryKey)?.pages.length ?? 1;
  void client.invalidateQueries(
    { queryKey: isOpen && pages === 1 ? queryKey : countKey(project), exact: true },
    // One that is on its way is enough.
    { cancelRefetch: false },
  );
}

export function useQueue(project: Project) {
  const list = useInfiniteQuery(queueQuery(project));
  return {
    list,
    items: allItems(list.data, (item) => item.key),
    total: list.data?.pages.at(-1)?.total,
  };
}

export const reviewsQuery = (project: Project, key: string) =>
  queryOptions({
    queryKey: [...caseKey(project, key), "reviews"],
    queryFn: ({ signal }) => request<Review[]>(`${casesUrl(project, key)}/reviews`, { signal }),
  });

/** What a decision makes of the state of a case. */
function stateAfter(before: CaseReview, made: Review): CaseReview {
  const known = { ...before, has_history: true };
  if (made.action === "commented") return known;
  const decided = { ...known, submitted_by: null, submitted_at: null };
  if (made.action !== "approved") return { ...decided, status: "changes_requested" };
  return {
    ...decided,
    status: "approved",
    approved_version: made.version,
    approved_by: made.created_by,
    approved_at: made.created_at,
    approved_by_author: made.by_author,
  };
}

/** Shows a finished change at once. Reloading goes on in the background. */
export function useUpdateReviews() {
  const project = useProject();
  const queryClient = useQueryClient();
  const reload = (key: string) => {
    void queryClient.invalidateQueries({ queryKey: caseKey(project, key) });
    void queryClient.invalidateQueries({ queryKey: queueKey(project) });
  };
  return {
    /** For a case that was submitted or taken back. */
    moved(saved: TestCase) {
      queryClient.setQueryData(caseQuery(project, saved.key).queryKey, saved);
      reload(saved.key);
    },
    /** For a comment or a decision. */
    reviewed(key: string, made: Review) {
      queryClient.setQueryData(caseQuery(project, key).queryKey, (item) =>
        item && { ...item, review: stateAfter(item.review, made) },
      );
      queryClient.setQueryData(reviewsQuery(project, key).queryKey, (list) => list && [made, ...list]);
      if (made.action !== "commented") {
        queryClient.setQueryData<number>(countKey(project), (total) => total && total - 1);
        queryClient.setQueryData<InfiniteData<PageOf<WaitingCase>>>(
          listKey(project),
          (list) =>
            list && {
              ...list,
              pages: list.pages.map((page) => ({
                ...page,
                items: page.items.filter((item) => item.key !== key),
                total: page.total - 1,
              })),
            },
        );
      }
      reload(key);
    },
    /** When what is on screen may be out of date. */
    reload,
  };
}
