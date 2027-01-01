import { useInfiniteQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { Page } from "../../components/Page";
import { Empty, LoadError, Loading, SlowHint, errorMessage } from "../../components/states";
import { request } from "../../lib/api";
import { keepFocusInPage } from "../../lib/focus";
import { formatDateTime } from "../../lib/formats";
import { useProject } from "../../lib/projects";
import { hasRole } from "../../lib/roles";
import { useBusy } from "../../lib/useBusy";
import { ExportButton } from "../case-transfer/ExportButton";
import { TagList } from "../tags/TagList";
import {
  KIND_LABELS,
  PRIORITY_LABELS,
  STATUS_LABELS,
  listKey,
  type CaseList,
  type CaseSummary,
} from "./api";
import { BulkBar } from "./BulkTags";
import { FilterBar } from "./FilterBar";
import { countChosen, readFilters, searchUrl, writeFilters, type Filters } from "./filters";

const PAGE_SIZE = 50;

interface Selection {
  address: string;
  keys: Set<string>;
}

export function CasesPage() {
  const project = useProject();
  const [search, setSearch] = useSearchParams();
  const filters = readFilters(search);
  const address = writeFilters(filters);
  const { archived } = filters;
  const mayWrite = hasRole(project.role, "qa_engineer");
  const list = useInfiniteQuery({
    queryKey: [...listKey(project), archived, address],
    queryFn: ({ signal, pageParam }) =>
      request<CaseList>(searchUrl(project, filters, PAGE_SIZE, pageParam), { signal }),
    initialPageParam: null as string | null,
    getNextPageParam: (page) => page.next_cursor,
    // It would load every page again that "Load more" has brought so far.
    refetchOnWindowFocus: false,
    // The earlier results stay until the new ones are there, but never in the other tab.
    placeholderData: (earlier, query) => (query?.queryKey[3] === archived ? earlier : undefined),
  });
  const isUpdating = list.isPlaceholderData;
  // Read here, not in loadMore: the page only renders again for what it reads.
  const { isRefetching } = list;
  const run = useBusy();
  // A case that changed between two pages can be in both.
  const cases = [
    ...new Map(
      list.data?.pages.flatMap((page) => page.items).map((item) => [item.key, item]),
    ).values(),
  ];
  const total = list.data?.pages.at(-1)?.total ?? 0;
  const actions = (
    <div className="page-actions">
      {hasRole(project.role, "qa_lead") && (
        <Link className="button" to="import">
          Import
        </Link>
      )}
      <ExportButton filters={filters} total={list.data && !isUpdating ? total : undefined} />
      {mayWrite && (
        <Link className="button primary" to="new">
          New case
        </Link>
      )}
    </div>
  );

  /** The selection belongs to the filters it was made with, and only counts rows on screen. */
  const [selection, setSelection] = useState<Selection>({ address, keys: new Set() });
  // Emptied, not hidden, or it would be back with the earlier filters.
  if (selection.address !== address) setSelection({ address, keys: new Set() });
  const maySelect = mayWrite && !archived;
  const selected =
    maySelect && !isUpdating
      ? cases.filter((item) => selection.keys.has(item.key))
      : [];
  const select = (keys: Iterable<string>) => setSelection({ address, keys: new Set(keys) });
  const [isChanging, setIsChanging] = useState(false);

  function change(next: Partial<Filters>) {
    // At once, or a second quick change would start from the old filters.
    setSearch(writeFilters({ ...filters, ...next }), { replace: true, flushSync: true });
  }
  /** Counts up to empty the search field, also of words that are not in the address yet. */
  const [cleared, setCleared] = useState(0);
  function clear() {
    setCleared(cleared + 1);
    change({ q: "", tags: [], match: "all", priority: [], kind: [], status: [], sort: "" });
  }
  const isFiltered = filters.q !== "" || countChosen(filters) > 0;
  const inTab = (tab: boolean) => `?${writeFilters({ ...filters, archived: tab })}`;

  async function loadMore() {
    // It takes over from a reload in the background, which then starts again.
    const wasReloading = isRefetching;
    const { isError } = await list.fetchNextPage();
    if (wasReloading && !isError) void list.refetch();
    // The button is gone after the last page.
    keepFocusInPage();
  }

  return (
    <Page title="Test cases" actions={actions}>
      <nav className="tabs" aria-label="Which test cases">
        <Link to={inTab(false)} aria-current={archived ? undefined : "page"}>
          Current
        </Link>
        <Link to={inTab(true)} aria-current={archived ? "page" : undefined}>
          Archived
        </Link>
      </nav>
      <FilterBar
        cleared={cleared}
        filters={filters}
        isPaused={isChanging}
        onChange={change}
        onClear={clear}
      />
      {list.isPending && <Loading label="Loading test cases" />}
      {list.isError && !list.data && (
        <LoadError error={list.error} onRetry={() => void list.refetch()} />
      )}
      {list.data && cases.length === 0 && !isFiltered && (
        <NoCases archived={archived} mayWrite={mayWrite} />
      )}
      {list.data && cases.length === 0 && isFiltered && (
        <Empty title="No cases match">
          <p>Try fewer words or filters.{!archived && " Archived cases are in the other tab."}</p>
          <button
            type="button"
            className="button"
            onClick={() => {
              clear();
              keepFocusInPage();
            }}
          >
            Clear filters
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
      {cases.length > 0 && (
        <div className="table-wrap" aria-busy={isUpdating}>
          <table className="case-table">
            <thead>
              <tr>
                {maySelect && (
                  <th scope="col" className="check">
                    <SelectAll
                      all={cases.length}
                      selected={selected.length}
                      disabled={isUpdating}
                      onChange={(all) => select(all ? cases.map((item) => item.key) : [])}
                    />
                  </th>
                )}
                <th scope="col">Key</th>
                <th scope="col">Title</th>
                <th scope="col">Tags</th>
                <th scope="col">Priority</th>
                <th scope="col">Kind</th>
                <th scope="col">Status</th>
                <th scope="col">Version</th>
                <th scope="col">Last change</th>
              </tr>
            </thead>
            <tbody>
              {cases.map((item) => (
                <CaseRow key={item.key} item={item}>
                  {maySelect && (
                    <td className="check">
                      <label>
                        <input
                          type="checkbox"
                          id={`select-${item.key}`}
                          aria-label={`Select ${item.key}`}
                          checked={selected.includes(item)}
                          disabled={isUpdating}
                          onChange={(event) => {
                            const keys = new Set(selected.map(({ key }) => key));
                            if (event.target.checked) keys.add(item.key);
                            else keys.delete(item.key);
                            select(keys);
                          }}
                        />
                      </label>
                    </td>
                  )}
                </CaseRow>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {/* Also in the other tab, where the answer to a change can still arrive. */}
      {mayWrite && (
        <BulkBar selected={selected} onClear={() => select([])} onOpenChange={setIsChanging} />
      )}
      <div className="load-more">
        {/* Always there, because a live region added with its text may go unread. */}
        <p role="status" className={cases.length === 0 ? "visually-hidden" : undefined}>
          {list.data &&
            !isUpdating &&
            (cases.length > 0
              ? `Showing ${cases.length.toLocaleString("en")} of ${total.toLocaleString("en")}`
              : isFiltered && "0 test cases")}
        </p>
        {list.isFetchNextPageError && (
          <p className="form-error" role="alert">
            {errorMessage(list.error)}
          </p>
        )}
        {list.hasNextPage && !isUpdating && (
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
    </Page>
  );
}

interface SelectAllProps {
  all: number;
  selected: number;
  disabled: boolean;
  onChange: (all: boolean) => void;
}

/** All rows that are loaded, not all that match. */
function SelectAll({ all, selected, disabled, onChange }: SelectAllProps) {
  const box = useRef<HTMLInputElement>(null);
  const isPart = selected > 0 && selected < all;
  useEffect(() => {
    if (box.current) box.current.indeterminate = isPart;
  }, [isPart]);
  return (
    <label>
      <input
        ref={box}
        type="checkbox"
        aria-label="Select all shown"
        checked={selected > 0 && selected === all}
        disabled={disabled}
        onChange={(event) => onChange(event.target.checked)}
      />
    </label>
  );
}

function CaseRow({ item, children }: { item: CaseSummary; children: ReactNode }) {
  return (
    <tr>
      {children}
      <td>
        <code className="case-key">{item.key}</code>
      </td>
      <td className="case-title">
        <Link to={item.key}>{item.title}</Link>
      </td>
      <td>{item.tags.length > 0 && <TagList tags={item.tags} />}</td>
      <td>{PRIORITY_LABELS[item.priority]}</td>
      <td>{KIND_LABELS[item.kind]}</td>
      <td>{STATUS_LABELS[item.status]}</td>
      <td>{item.version}</td>
      <td className="last-change">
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
