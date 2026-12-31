import { useInfiniteQuery, useMutation } from "@tanstack/react-query";
import { useState, type MouseEvent } from "react";
import { createPortal } from "react-dom";
import { Dialog } from "../../components/Dialog";
import { SearchField } from "../../components/SearchField";
import { FormError, LoadError, Loading, SlowHint } from "../../components/states";
import { ApiError } from "../../lib/api";
import { countOf } from "../../lib/formats";
import { useProject } from "../../lib/projects";
import type { SharedSteps } from "../cases/api";
import { LoadMore } from "./LoadMore";
import { allItems, libraryQuery, loadShared, type SharedStepSummary } from "./api";

interface Props {
  /** How many more steps the test case can have. */
  room: number;
  onInsert: (shared: SharedSteps) => void;
  onClose: () => void;
  /** From `useOneClick`: the second click of a double click must not hit the editor below. */
  changeOnce: (event: MouseEvent<HTMLElement>, action: () => void) => void;
}

/** Picks a shared step for the test case that is being edited. */
export function InsertDialog({ room, onInsert, onClose, changeOnce }: Props) {
  const project = useProject();
  const [q, setQ] = useState("");
  const list = useInfiniteQuery({
    ...libraryQuery(project, false, q),
    // Someone may have just made one in another tab, as the text below suggests.
    staleTime: 0,
    placeholderData: (earlier) => earlier,
  });
  const items = allItems(list.data, (item) => item.id);
  const pick = useMutation({
    // The list has no steps, and one of them may have changed since it was loaded.
    mutationFn: async (item: SharedStepSummary) => {
      const now = await loadShared(project, item.id);
      if (!now.is_archived) return now;
      const text = `The shared step ${now.name} is archived. Restore it before you add it.`;
      throw new ApiError(409, "conflict", text);
    },
    // It may be gone or archived by now.
    onError: () => void list.refetch(),
  });
  const isEmpty = list.data && items.length === 0;
  const create = (
    <a
      className="button"
      href={`/p/${project.slug}/shared-steps/new`}
      target="_blank"
      // Without this the new tab does not know who is signed in here.
      rel="opener"
    >
      New shared step <span className="visually-hidden">in a new tab</span>
    </a>
  );
  return createPortal(
    // Outside of the form of the test case, or Enter in here would save that. React
    // still passes events on to it, so they stop here.
    <div onSubmit={(event) => event.stopPropagation()} onChange={(event) => event.stopPropagation()}>
      <Dialog title="Insert a shared step" onClose={onClose}>
        <div className="insert-shared">
          <SearchField what="Shared steps" label="Search by name" q={q} onSearch={setQ} />
          {list.isPending && <Loading label="Loading shared steps" />}
          {list.isError && !list.data && (
            <LoadError error={list.error} onRetry={() => void list.refetch()} />
          )}
          {isEmpty && !q && (
            <>
              <h3>No shared steps yet</h3>
              <p>
                Create one in a new tab. What you typed here stays, and the new one appears in this
                list when you come back.
              </p>
            </>
          )}
          {isEmpty && q && <p>No shared step has these words in its name.</p>}
          {items.length > 0 && (
            <ul aria-label="Shared steps" aria-busy={list.isPlaceholderData}>
              {items.map((item) => {
                const isTooLong = item.step_count > room;
                return (
                  <li key={item.id}>
                    <div>
                      <strong>{item.name}</strong>
                      <p className="hint">
                        {countOf(item.step_count, "step")}
                        {isTooLong && `. There is only room for ${room} more in this test case.`}
                      </p>
                    </div>
                    <button
                      type="button"
                      className="button"
                      aria-disabled={isTooLong || pick.isPending}
                      onClick={(event) => {
                        if (pick.isPending) return;
                        changeOnce(event, () =>
                          pick.mutate(item, {
                            // Not called once the dialog is closed: that cancels it.
                            onSuccess: ({ id, name, steps }) =>
                              onInsert({ shared_step_id: id, name, steps }),
                          }),
                        );
                      }}
                    >
                      Insert <span className="visually-hidden">{item.name}</span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
          <LoadMore
            list={{ ...list, hasNextPage: list.hasNextPage && !list.isPlaceholderData }}
            shown={items.length}
            total={list.data?.pages.at(-1)?.total}
            none={q && "0 shared steps"}
          />
          <FormError error={pick.error} />
          {pick.isPending && <SlowHint />}
          <div className="actions">
            {create}
            <button type="button" className="button" onClick={onClose}>
              Cancel
            </button>
          </div>
        </div>
      </Dialog>
    </div>,
    document.body,
  );
}
