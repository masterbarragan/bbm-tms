import { useInfiniteQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { Page } from "../../components/Page";
import { SearchField } from "../../components/SearchField";
import { Empty, LoadError, Loading, SlowHint } from "../../components/states";
import { keepFocusInPage } from "../../lib/focus";
import { SEARCH_LIMIT, formatDateTime } from "../../lib/formats";
import { useProject } from "../../lib/projects";
import { hasRole } from "../../lib/roles";
import { LoadMore } from "./LoadMore";
import { allItems, libraryQuery } from "./api";

export function LibraryPage() {
  const project = useProject();
  const [search, setSearch] = useSearchParams();
  const archived = search.get("view") === "archived";
  const q = (search.get("q") ?? "").trim().slice(0, SEARCH_LIMIT);
  const mayWrite = hasRole(project.role, "qa_engineer");
  const list = useInfiniteQuery({
    ...libraryQuery(project, archived, q),
    // It would load every page again that "Load more" has brought so far.
    refetchOnWindowFocus: false,
    // The earlier results stay until the new ones are there, but never in the other tab.
    placeholderData: (earlier, query) => (query?.queryKey[3] === archived ? earlier : undefined),
  });
  const isUpdating = list.isPlaceholderData;
  const items = allItems(list.data, (item) => item.id);
  /** Counts up to empty the search field, also of words that are not in the address yet. */
  const [cleared, setCleared] = useState(0);

  const address = (view: boolean, words: string) =>
    `?${new URLSearchParams({ ...(view && { view: "archived" }), ...(words && { q: words }) }).toString()}`;
  const find = (words: string) =>
    setSearch(address(archived, words), { replace: true, flushSync: true });

  return (
    <Page
      title="Shared steps"
      actions={
        mayWrite && (
          <Link className="button primary" to="new">
            New shared step
          </Link>
        )
      }
    >
      <nav className="tabs" aria-label="Which shared steps">
        <Link to={address(false, q)} aria-current={archived ? undefined : "page"}>
          Current
        </Link>
        <Link to={address(true, q)} aria-current={archived ? "page" : undefined}>
          Archived
        </Link>
      </nav>
      <div className="filters">
        <div className="filter-row">
          <SearchField key={cleared} what="Shared steps" label="Search by name" q={q} onSearch={find} />
        </div>
      </div>
      {list.isPending && <Loading label="Loading shared steps" />}
      {list.isError && !list.data && (
        <LoadError error={list.error} onRetry={() => void list.refetch()} />
      )}
      {list.data && items.length === 0 && !q && (
        <NothingHere archived={archived} mayWrite={mayWrite} />
      )}
      {list.data && items.length === 0 && q && (
        <Empty title="No shared steps match">
          <p>Try fewer words.{!archived && " Archived ones are in the other tab."}</p>
          <button
            type="button"
            className="button"
            onClick={() => {
              setCleared(cleared + 1);
              find("");
              keepFocusInPage();
            }}
          >
            Clear search
          </button>
        </Empty>
      )}
      {isUpdating && (
        <div className="updating">
          <span className="spinner" aria-hidden="true" />
          <p>Updating the list</p>
          <SlowHint />
        </div>
      )}
      {items.length > 0 && (
        <div className="table-wrap" aria-busy={isUpdating}>
          <table className="case-table">
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Steps</th>
                <th scope="col">Test cases</th>
                <th scope="col">Last change</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={item.id}>
                  <td className="case-title">
                    <Link to={String(item.id)}>{item.name}</Link>
                  </td>
                  <td>{item.step_count}</td>
                  <td>{item.case_count.toLocaleString("en")}</td>
                  <td className="last-change">
                    {formatDateTime(item.updated_at)}
                    <br />
                    <span className="muted">{item.updated_by}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <LoadMore
        list={{ ...list, hasNextPage: list.hasNextPage && !isUpdating }}
        shown={items.length}
        total={isUpdating ? undefined : list.data?.pages.at(-1)?.total}
        none={q && "0 shared steps"}
      />
    </Page>
  );
}

function NothingHere({ archived, mayWrite }: { archived: boolean; mayWrite: boolean }) {
  if (archived) {
    return (
      <Empty title="No archived shared steps">
        <p>
          Archive a shared step that nobody should add to a test case any more. Test cases that use
          it keep it.
        </p>
      </Empty>
    );
  }
  return (
    <Empty title="No shared steps yet">
      <p>
        A shared step is a group of steps that you write once and use in many test cases, such as
        “Sign in as a customer”. When the product changes, you edit it in one place.
      </p>
      {mayWrite ? (
        <Link className="button" to="new">
          Write the first shared step
        </Link>
      ) : (
        <p>QA engineers of this project can write them.</p>
      )}
    </Empty>
  );
}
