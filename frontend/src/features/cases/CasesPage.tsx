import { useInfiniteQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";
import { Page } from "../../components/Page";
import { Empty, LoadError, Loading, errorMessage } from "../../components/states";
import { request } from "../../lib/api";
import { keepFocusInPage } from "../../lib/focus";
import { formatDateTime } from "../../lib/formats";
import { useProject } from "../../lib/projects";
import { hasRole } from "../../lib/roles";
import { useBusy } from "../../lib/useBusy";
import {
  KIND_LABELS,
  PRIORITY_LABELS,
  STATUS_LABELS,
  casesUrl,
  listKey,
  type CaseList,
  type CaseSummary,
} from "./api";

const PAGE_SIZE = 50;

export function CasesPage() {
  const project = useProject();
  const [search] = useSearchParams();
  const archived = search.get("view") === "archived";
  const mayWrite = hasRole(project.role, "qa_engineer");
  const list = useInfiniteQuery({
    queryKey: [...listKey(project), archived],
    queryFn: ({ signal, pageParam }) =>
      request<CaseList>(
        `${casesUrl(project)}?archived=${archived}&limit=${PAGE_SIZE}${pageParam ? `&cursor=${pageParam}` : ""}`,
        { signal },
      ),
    initialPageParam: null as string | null,
    getNextPageParam: (page) => page.next_cursor,
    // It would load every page again that "Load more" has brought so far.
    refetchOnWindowFocus: false,
  });
  // Read here, not in loadMore: the page only renders again for what it reads.
  const { isRefetching } = list;
  const run = useBusy();
  const cases = list.data?.pages.flatMap((page) => page.items) ?? [];
  const total = list.data?.pages.at(-1)?.total ?? 0;
  const newCase = mayWrite && (
    <Link className="button primary" to="new">
      New case
    </Link>
  );

  async function loadMore() {
    // It takes over from a reload in the background, which then starts again.
    const wasReloading = isRefetching;
    const { isError } = await list.fetchNextPage();
    if (wasReloading && !isError) void list.refetch();
    // The button is gone after the last page.
    keepFocusInPage();
  }

  return (
    <Page title="Test cases" actions={newCase}>
      <nav className="tabs" aria-label="Which test cases">
        <Link to="." aria-current={archived ? undefined : "page"}>
          Current
        </Link>
        <Link to="?view=archived" aria-current={archived ? "page" : undefined}>
          Archived
        </Link>
      </nav>
      {list.isPending && <Loading label="Loading test cases" />}
      {list.isError && !list.data && (
        <LoadError error={list.error} onRetry={() => void list.refetch()} />
      )}
      {list.data && cases.length === 0 && <NoCases archived={archived} mayWrite={mayWrite} />}
      {cases.length > 0 && (
        <>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Key</th>
                  <th scope="col">Title</th>
                  <th scope="col">Priority</th>
                  <th scope="col">Kind</th>
                  <th scope="col">Status</th>
                  <th scope="col">Version</th>
                  <th scope="col">Last change</th>
                </tr>
              </thead>
              <tbody>
                {cases.map((item) => (
                  <CaseRow key={item.key} item={item} />
                ))}
              </tbody>
            </table>
          </div>
          <div className="load-more">
            <p role="status">
              Showing {cases.length.toLocaleString("en")} of {total.toLocaleString("en")}
            </p>
            {list.isFetchNextPageError && (
              <p className="form-error" role="alert">
                {errorMessage(list.error)}
              </p>
            )}
            {list.hasNextPage && (
              <button
                type="button"
                className="button"
                // Not `disabled`, which would drop the keyboard focus.
                aria-disabled={list.isFetchingNextPage}
                onClick={() => run(loadMore)}
              >
                {list.isFetchingNextPage
                  ? "Loading more"
                  : list.isFetchNextPageError
                    ? "Try again"
                    : "Load more"}
              </button>
            )}
          </div>
        </>
      )}
    </Page>
  );
}

function CaseRow({ item }: { item: CaseSummary }) {
  return (
    <tr>
      <td>
        <code className="case-key">{item.key}</code>
      </td>
      <td className="case-title">
        <Link to={item.key}>{item.title}</Link>
      </td>
      <td>{PRIORITY_LABELS[item.priority]}</td>
      <td>{KIND_LABELS[item.kind]}</td>
      <td>{STATUS_LABELS[item.status]}</td>
      <td>{item.version}</td>
      <td className="nowrap">
        {formatDateTime(item.updated_at)}
        <br />
        <span className="muted">{item.updated_by}</span>
      </td>
    </tr>
  );
}

function NoCases({ archived, mayWrite }: { archived: boolean; mayWrite: boolean }) {
  if (archived) {
    return (
      <Empty title="No archived test cases">
        <p>Archive a test case that is out of date. It keeps its key and history here.</p>
      </Empty>
    );
  }
  return (
    <Empty title="No test cases yet">
      <p>
        A test case says how to check one thing: what has to be ready, the steps to take, and what
        should happen.
      </p>
      {mayWrite ? (
        <Link className="button" to="new">
          Write the first case
        </Link>
      ) : (
        <p>QA engineers of this project can write them.</p>
      )}
    </Empty>
  );
}
