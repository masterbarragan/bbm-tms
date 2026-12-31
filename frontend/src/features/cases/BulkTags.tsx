import { useMutation } from "@tanstack/react-query";
import { useEffect, useLayoutEffect, useRef, useState, type MouseEvent } from "react";
import { flushSync } from "react-dom";
import { Dialog } from "../../components/Dialog";
import { Form } from "../../components/Form";
import { FormError, SlowHint, errorMessage } from "../../components/states";
import { ApiError, request } from "../../lib/api";
import { keepFocusInPage } from "../../lib/focus";
import { useProject } from "../../lib/projects";
import { useOneClick } from "../../lib/useOneClick";
import { TagPicker } from "../tags/TagPicker";
import { withTyped } from "../tags/api";
import { casesUrl, useUpdateCases, type CaseSummary } from "./api";

/** The server takes no more in one change. */
const MOST = 500;

const count = (number: number) => `${number.toLocaleString("en")} ${number === 1 ? "case" : "cases"}`;

function resultMessage({ changed, unchanged }: { changed: number; unchanged: number }) {
  if (changed === 0) return `Nothing was changed. ${unchanged === 1 ? "The case fits" : `All ${unchanged} cases fit`} already.`;
  return `${count(changed)} changed${unchanged > 0 ? `, ${unchanged} already fit` : ""}.`;
}

/** The lowest row in view, so that whoever uses the bar goes on from the same place. */
function rowAbove(bar: HTMLElement | null) {
  const top = bar?.getBoundingClientRect().top ?? 0;
  return [...document.querySelectorAll<HTMLElement>("td.check input")].findLast(
    (box) => box.getBoundingClientRect().bottom <= top,
  );
}

/** The button that had the focus went with the selection. Whoever is elsewhere by now stays there. */
function takeLostFocus(button: HTMLButtonElement | null) {
  if (document.activeElement === document.body) button?.focus();
}

/** One request, with everything that it changes. */
interface Change {
  keys: string[];
  add: string[];
  remove: string[];
}

/**
 * It belongs to the bar, not to the dialog: a sleeping server can take a minute,
 * and whoever closed the dialog meanwhile still learns how it ended.
 */
function useChangeTags(onSuccess: (result: string) => void, onError: (reason: string) => void) {
  const project = useProject();
  const cases = useUpdateCases();
  return useMutation({
    mutationFn: async (change: Change) => {
      try {
        return await request<{ changed: number; unchanged: number }>(`${casesUrl(project)}/bulk-tags`, {
          method: "POST",
          body: change,
        });
      } catch (error) {
        if (!(error instanceof ApiError)) throw error;
        // The server counts the tags. Here they share one field.
        const details = error.details.map((item) => ({ ...item, field: item.field.replace(/\.\d+$/, "") }));
        throw new ApiError(error.status, error.code, error.message, details);
      }
    },
    onSuccess: (result, { keys, add, remove }) => {
      cases.tagged(keys, add, remove);
      onSuccess(resultMessage(result));
    },
    onError: (error, { keys }) => {
      // One of them may be archived or gone by now.
      cases.reloadAll();
      onError(`Changing the tags of ${count(keys.length)} failed. ${errorMessage(error)}`);
    },
  });
}

const OPEN_ID = "change-tags";

interface Props {
  selected: CaseSummary[];
  onClear: () => void;
  /** Has to stay the same function, such as the setter of a state. */
  onOpenChange: (isOpen: boolean) => void;
}

/** The bar is below the list, so that the rows stay where they are when it appears. */
export function BulkBar({ selected, onClear, onOpenChange }: Props) {
  const bar = useRef<HTMLElement>(null);
  /** What was selected when the dialog opened. */
  const [chosen, setChosen] = useState<CaseSummary[]>();
  /**
   * How the last change ended. It stays until it is dismissed or the next change
   * begins: it can arrive in the middle of a new selection or search.
   */
  const [result, setResult] = useState<{ text: string; isError: boolean }>();
  const { changeOnce, focusNext } = useOneClick();
  // No second change starts before the first is answered. So a dialog that is open
  // when the answer comes is the one that asked, and only that one closes.
  const isOpen = chosen !== undefined;
  // Also when the bar goes away with an open dialog, as after a change of the role.
  useEffect(() => {
    onOpenChange(isOpen);
    return () => onOpenChange(false);
  }, [isOpen, onOpenChange]);
  const save = useChangeTags(
    (text) => {
      setResult({ text, isError: false });
      if (!isOpen) return;
      setChosen(undefined);
      onClear();
    },
    (text) => {
      if (!isOpen) setResult({ text, isError: true });
    },
  );
  const hasSelection = selected.length > 0;
  const isTooMany = selected.length > MOST;
  const isOff = isTooMany || save.isPending;
  const isWaiting = save.isPending && !isOpen;
  const news = isWaiting ? `Changing the tags of ${count(save.variables.keys.length)}.` : result?.text;
  const isShown = hasSelection || news !== undefined;
  // It may appear on top of the row that was just selected by keyboard. With a
  // pointer nothing moves, or a second click would hit another row.
  useLayoutEffect(() => {
    const focused = document.activeElement;
    if (isShown && focused?.matches("td.check input:focus-visible")) {
      focused.scrollIntoView({ block: "nearest" });
    }
  }, [isShown]);
  /** The rows below the bar get into view, and the second tap of a double tap would open one. */
  const leave = (event: MouseEvent<HTMLElement>, action: () => void) =>
    changeOnce(event, () => {
      const row = rowAbove(bar.current);
      flushSync(action);
      focusNext([OPEN_ID, ...(row ? [row.id] : []), "main"]);
    });
  const close = () => {
    setChosen(undefined);
    keepFocusInPage();
  };
  return (
    <>
      <section
        ref={bar}
        className={isShown ? "card bulk-bar" : "visually-hidden"}
        aria-label={isShown ? "Selected test cases" : undefined}
      >
        {/* Both are always there, because a live region added with its text may go unread. */}
        <div className="bulk-line">
          <p role="status" className={!isWaiting && result?.isError ? "form-error" : undefined}>
            {news}
          </p>
          {isWaiting && <SlowHint />}
          {!isWaiting && result && (
            <button
              ref={takeLostFocus}
              type="button"
              className="button"
              onClick={(event) => leave(event, () => setResult(undefined))}
            >
              Dismiss
            </button>
          )}
        </div>
        <div className="bulk-line">
          <p role="status">
            {hasSelection &&
              `${count(selected.length)} selected.${isTooMany ? ` At most ${MOST} can change at once.` : ""}`}
          </p>
          {hasSelection && (
            <>
              <button
                type="button"
                id={OPEN_ID}
                className="button primary"
                aria-disabled={isOff}
                onClick={() => {
                  if (isOff) return;
                  save.reset();
                  setResult(undefined);
                  setChosen(selected);
                }}
              >
                Change tags
              </button>
              <button type="button" className="button" onClick={(event) => leave(event, onClear)}>
                Clear selection
              </button>
            </>
          )}
        </div>
      </section>
      {/* Not in the bar, which goes away if somebody archives the selected cases meanwhile. */}
      {chosen && <BulkDialog chosen={chosen} selected={selected} save={save} onClose={close} />}
    </>
  );
}

/**
 * Says which of the chosen cases a change leaves out, and what it does change. They
 * may be archived, or only have moved to a part of the list that is not loaded.
 */
function goneMessage(gone: string[], left: number) {
  if (gone.length === 0) return "";
  if (left === 0) return "The list no longer shows any of the chosen cases, so there is nothing to change.";
  const named = gone.slice(0, 5).join(", ");
  const more = gone.length > 5 ? ` and ${gone.length - 5} more` : "";
  return `The list no longer shows ${named}${more}. Only the other ${left === 1 ? "case" : count(left)} will change.`;
}

interface DialogProps {
  chosen: CaseSummary[];
  /** Fewer than `chosen` once a reload no longer shows some of them. */
  selected: CaseSummary[];
  save: ReturnType<typeof useChangeTags>;
  /** Also possible while the request runs, which it does not stop. */
  onClose: () => void;
}

function BulkDialog({ chosen, selected, save, onClose }: DialogProps) {
  const present = [...new Set(chosen.flatMap((item) => item.tags))].sort();
  const [add, setAdd] = useState({ tags: [] as string[], text: "" });
  const [remove, setRemove] = useState({ tags: [] as string[], text: "" });
  const added = withTyped(add.tags, add.text);
  const removed = withTyped(remove.tags, remove.text);
  const stillSelected = new Set(selected.map((item) => item.key));
  // The title, the bar and the request name the same cases. A request on its way keeps its own.
  const keys = save.isPending
    ? save.variables.keys
    : chosen.map((item) => item.key).filter((key) => stillSelected.has(key));
  const gone = chosen.map((item) => item.key).filter((key) => !keys.includes(key));
  const isEmpty = keys.length === 0;
  return (
    <Dialog title={isEmpty ? "Change tags" : `Change tags of ${count(keys.length)}`} onClose={onClose}>
      <Form onSubmit={() => (isEmpty ? undefined : save.mutateAsync({ keys, add: added, remove: removed }))}>
        <TagPicker
          label="Add tags"
          name="add"
          tags={add.tags}
          text={add.text}
          onChange={(tags, text) => setAdd({ tags, text })}
          locked={save.isPending}
          required={added.length === 0 && removed.length === 0}
          error={save.error}
        />
        <TagPicker
          label="Remove tags"
          name="remove"
          suggested={present}
          tags={remove.tags}
          text={remove.text}
          onChange={(tags, text) => setRemove({ tags, text })}
          locked={save.isPending}
          error={save.error}
        />
        <FormError error={save.error} fields={["add", "remove"]} />
        <p role="status" className={gone.length === 0 ? "visually-hidden" : undefined}>
          {goneMessage(gone, keys.length)}
        </p>
        {save.isPending && <SlowHint />}
        <div className="actions">
          <button type="button" className="button" onClick={onClose}>
            {save.isPending ? "Close" : "Cancel"}
          </button>
          <button type="submit" className="button primary" aria-disabled={save.isPending || isEmpty}>
            {save.isPending ? "Changing" : "Change tags"}
          </button>
        </div>
      </Form>
    </Dialog>
  );
}
