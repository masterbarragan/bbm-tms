import type { UseInfiniteQueryResult } from "@tanstack/react-query";
import { errorMessage } from "../../components/states";
import { keepFocusInPage } from "../../lib/focus";
import { useBusy } from "../../lib/useBusy";

/** Below a list: how much of it is shown, and a button for the rest. */
export function LoadMore(props: {
  list: Pick<
    UseInfiniteQueryResult,
    "hasNextPage" | "isFetchingNextPage" | "isFetchNextPageError" | "error" | "fetchNextPage"
  >;
  shown: number;
  /** Undefined while it loads. */
  total: number | undefined;
  /** What to say when there is nothing. */
  none?: string;
}) {
  const { list, shown, total, none } = props;
  const run = useBusy();
  return (
    <div className="load-more">
      {/* Always there, because a live region added with its text may go unread. */}
      <p role="status" className={shown === 0 ? "visually-hidden" : undefined}>
        {total !== undefined &&
          (shown > 0
            ? `Showing ${shown.toLocaleString("en")} of ${total.toLocaleString("en")}`
            : none)}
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
          onClick={() =>
            run(async () => {
              await list.fetchNextPage();
              // The button is gone after the last page.
              keepFocusInPage();
            })
          }
        >
          {list.isFetchingNextPage
            ? "Loading more"
            : list.isFetchNextPageError
              ? "Try again"
              : "Load more"}
        </button>
      )}
    </div>
  );
}
