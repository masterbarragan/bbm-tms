import { useQuery } from "@tanstack/react-query";
import { useEffect, useEffectEvent, useId, useRef, useState, type KeyboardEvent } from "react";
import { flushSync } from "react-dom";
import { useLocation, useNavigate } from "react-router";
import { Dialog } from "../../components/Dialog";
import { SlowHint } from "../../components/states";
import { request } from "../../lib/api";
import { focusMain } from "../../lib/focus";
import { SEARCH_LIMIT } from "../../lib/formats";
import { projectKey, type Project } from "../../lib/projects";
import type { CaseList } from "./api";
import { readFilters, searchUrl, writeFilters } from "./filters";

const MOST = 8;
const TYPING_PAUSE_MS = 200;
const isMac = /Mac|iPhone|iPad/.test(navigator.userAgent);

/** The Search button in the top bar, and its keys on every page of a project. */
export function QuickSearch({ project }: { project: Project }) {
  const [open, setOpen] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();
  const isLeaving = useRef(false);
  useEffect(() => {
    if (!isLeaving.current) return;
    isLeaving.current = false;
    focusMain();
  }, [location]);

  const onKey = useEffectEvent((event: globalThis.KeyboardEvent) => {
    const isShortcut = (event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey;
    if (!isShortcut || event.key.toLowerCase() !== "k") return;
    event.preventDefault();
    // Not on top of a question that waits for an answer.
    if (!document.querySelector("dialog[open]")) setOpen(true);
  });
  useEffect(() => {
    const listener = (event: globalThis.KeyboardEvent) => onKey(event);
    window.addEventListener("keydown", listener);
    return () => window.removeEventListener("keydown", listener);
  }, []);

  function go(path: string) {
    // Closed first, or it would give the focus back on the next page.
    flushSync(() => setOpen(false));
    isLeaving.current = true;
    void navigate(`/p/${project.slug}/cases${path}`);
  }

  return (
    <>
      <button
        type="button"
        className="button search-button"
        aria-keyshortcuts="Control+K Meta+K"
        onClick={() => setOpen(true)}
      >
        Search <kbd aria-hidden="true">{isMac ? "⌘K" : "Ctrl K"}</kbd>
      </button>
      {open && <SearchDialog project={project} onClose={() => setOpen(false)} onGo={go} />}
    </>
  );
}

interface Props {
  project: Project;
  onClose: () => void;
  /** With a path inside the list of cases. */
  onGo: (path: string) => void;
}

function SearchDialog({ project, onClose, onGo }: Props) {
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const [text, setText] = useState("");
  const [asked, setAsked] = useState("");
  const [active, setActive] = useState(0);
  /** Counts how often the field was emptied. Earlier results only stay until then. */
  const [round, setRound] = useState(0);
  /** Enter came before the answer, so the first case opens when it is there. */
  const [openFirst, setOpenFirst] = useState(false);
  const words = text.trim();
  // After the dialog opened, or the browser would not know where the focus was.
  useEffect(() => input.current?.focus(), []);
  useEffect(() => {
    const timer = setTimeout(() => setAsked(words), TYPING_PAUSE_MS);
    return () => clearTimeout(timer);
  }, [words]);

  const filters = { ...readFilters(new URLSearchParams()), q: words };
  // Each text has its own answer, so a late one for older words is never shown.
  const found = useQuery({
    queryKey: projectKey(project, "case-search", round, words),
    // With its words, because it can be on screen while others are typed already.
    queryFn: async ({ signal }) => ({
      words,
      ...(await request<CaseList>(searchUrl(project, filters, MOST), { signal })),
    }),
    enabled: words !== "" && words === asked,
    // Never kept: any change of a case, also by somebody else, could make it wrong.
    staleTime: 0,
    gcTime: 0,
    // Only on screen until the next answer: nothing opens them by itself.
    placeholderData: (earlier, query) => (query?.queryKey[3] === round ? earlier : undefined),
  });
  const answer = words === "" ? undefined : found.data;
  const items = answer?.items ?? [];
  const hasFailed = words !== "" && found.isError && !found.data;
  const isUpdating = answer !== undefined && found.isPlaceholderData;
  const isSearching = words !== "" && !hasFailed && (!answer || isUpdating);
  const current = isUpdating ? undefined : items[active];
  const open = (key: string) => onGo(`/${encodeURIComponent(key)}`);

  const first = isUpdating ? undefined : items[0]?.key;
  const openNow = useEffectEvent((key: string) => open(key));
  useEffect(() => {
    if (!openFirst || first === undefined) return;
    // Not at once: closing has to finish first, which React cannot do inside an effect.
    const timer = setTimeout(() => openNow(first));
    return () => clearTimeout(timer);
  }, [openFirst, first]);

  function onKeyDown(event: KeyboardEvent) {
    if (event.nativeEvent.isComposing) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (items.length === 0 || isUpdating) return;
      const by = event.key === "ArrowDown" ? 1 : -1;
      setActive((active + by + items.length) % items.length);
    } else if (event.key === "Enter") {
      event.preventDefault();
      if (current) open(current.key);
      else if (isSearching) {
        setAsked(words);
        setOpenFirst(true);
      }
    }
  }

  return (
    <Dialog title="Search test cases" onClose={onClose}>
      <div className="quick-search">
        <input
          ref={input}
          // Not type="search": there the first Escape only empties the field.
          type="text"
          enterKeyHint="go"
          role="combobox"
          aria-label="Key or words"
          aria-expanded={items.length > 0}
          aria-controls={`${id}-list`}
          aria-autocomplete="list"
          aria-activedescendant={current && `${id}-${active}`}
          autoComplete="off"
          maxLength={SEARCH_LIMIT}
          value={text}
          onChange={(event) => {
            setText(event.target.value);
            if (!event.target.value.trim()) setRound(round + 1);
            setActive(0);
            setOpenFirst(false);
          }}
          onKeyDown={onKeyDown}
        />
        <ul
          id={`${id}-list`}
          role="listbox"
          aria-label="Test cases"
          aria-busy={isUpdating}
          hidden={items.length === 0}
        >
          {items.map((item, index) => (
            <li
              key={item.key}
              id={`${id}-${index}`}
              role="option"
              aria-selected={item === current}
              onPointerMove={() => !isUpdating && setActive(index)}
              onClick={() => open(item.key)}
            >
              <code className="case-key">{item.key}</code> {item.title}
            </li>
          ))}
        </ul>
        {answer && (
          // Its place is kept, so that the dialog does not jump. Not read out at each letter.
          <div className={isUpdating ? "updating" : "updating idle"} aria-hidden="true">
            <span className="spinner" />
            <p>Updating the results</p>
          </div>
        )}
        <div role="status">
          {words === "" && (
            <p className="muted">
              Type a key such as TC-1, or words from the title or steps. Small typing mistakes in a
              title are fine.
            </p>
          )}
          {isSearching && !answer && <p className="muted">Searching</p>}
          {isSearching && <SlowHint />}
          {answer && items.length === 0 && (
            <p className="plain-text">No cases match “{answer.words}”.</p>
          )}
          {items.length > 0 && (
            <p className="visually-hidden">
              {items.length === answer?.total
                ? `${items.length} found`
                : `The best ${items.length} of ${answer?.total}`}
            </p>
          )}
        </div>
        {hasFailed && (
          <div role="alert">
            <p className="form-error">Search failed. Try again.</p>
            <button
              type="button"
              className="button"
              onClick={() => {
                void found.refetch();
                input.current?.focus();
              }}
            >
              Try again
            </button>
          </div>
        )}
        <div className="actions">
          <button type="button" className="button" onClick={onClose}>
            Close
          </button>
          {words !== "" && (
            <button type="button" className="button" onClick={() => onGo(`?${writeFilters(filters)}`)}>
              See all results
            </button>
          )}
        </div>
      </div>
    </Dialog>
  );
}
