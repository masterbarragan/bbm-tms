import { useEffect, useEffectEvent, useId, useRef, useState } from "react";
import { SelectField, TextField } from "../../components/Field";
import { Form } from "../../components/Form";
import { keepFocusInPage } from "../../lib/focus";
import { TagPicker } from "../tags/TagPicker";
import { withTyped } from "../tags/api";
import {
  CHOICES,
  SORT_LABELS,
  TEXT_LIMIT,
  countChosen,
  type Choice,
  type Filters,
} from "./filters";

const TYPING_PAUSE_MS = 300;

interface Props {
  filters: Filters;
  onChange: (change: Partial<Filters>) => void;
  onClear: () => void;
  /** Changes when everything was cleared. */
  cleared: number;
  /** Words that were just typed wait, because a search would empty the selection. */
  isPaused: boolean;
}

/** The words, filters and order of the list of cases. The address holds them all. */
export function FilterBar({ filters, onChange, onClear, cleared, isPaused }: Props) {
  const chosen = countChosen(filters);
  const [open, setOpen] = useState(chosen > 0);
  const [tagText, setTagText] = useState("");
  const toggle = useRef<HTMLButtonElement>(null);
  const id = useId();
  return (
    <div className="filters">
      <div className="filter-row">
        <SearchField key={cleared} q={filters.q} isPaused={isPaused} onSearch={(q) => onChange({ q })} />
        <SelectField
          label="Sort by"
          name="sort"
          value={filters.sort}
          onChange={(event) => onChange({ sort: event.target.value as Filters["sort"] })}
        >
          <option value="">{filters.q ? "Best match" : SORT_LABELS.newest}</option>
          {Object.entries(SORT_LABELS)
            .filter(([value]) => filters.q || value !== "newest")
            .map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
        </SelectField>
        <button
          ref={toggle}
          type="button"
          className="button"
          aria-expanded={open}
          aria-controls={id}
          onClick={() => setOpen(!open)}
        >
          {chosen > 0 ? `Filters (${chosen})` : "Filters"}
        </button>
        {(chosen > 0 || filters.q) && (
          <button
            type="button"
            className="button subtle"
            onClick={() => {
              setTagText("");
              onClear();
              keepFocusInPage(toggle.current);
            }}
          >
            Clear filters
          </button>
        )}
      </div>
      <div id={id} className="card filter-panel" hidden={!open}>
        {open && (
          <>
            <div className="filter-tags">
              <TagPicker
                label="With tags"
                name="filter-tags"
                tags={filters.tags}
                text={tagText}
                onChange={(tags, text) => {
                  setTagText(text);
                  if (tags !== filters.tags) onChange({ tags: withTyped(tags, "") });
                }}
              />
              {filters.tags.length > 1 && (
                <SelectField
                  label="Cases need"
                  name="match"
                  value={filters.match}
                  onChange={(event) => onChange({ match: event.target.value as Filters["match"] })}
                >
                  <option value="all">All of these tags</option>
                  <option value="any">Any of these tags</option>
                </SelectField>
              )}
            </div>
            <Choices label="Priority" name="priority" filters={filters} onChange={onChange} />
            <Choices label="Kind" name="kind" filters={filters} onChange={onChange} />
            <Choices label="Status" name="status" filters={filters} onChange={onChange} />
          </>
        )}
      </div>
    </div>
  );
}

/** Searches when the typing pauses, or at once with Enter. */
function SearchField(props: { q: string; isPaused: boolean; onSearch: (q: string) => void }) {
  const { q, isPaused, onSearch } = props;
  const [text, setText] = useState(q);
  const [shown, setShown] = useState(q);
  /** What this field asked for last. Any other `q` comes from a link, Back or "Clear filters". */
  const [asked, setAsked] = useState<string | null>(null);
  if (q !== shown) {
    setShown(q);
    if (q !== asked) {
      setText(q);
      setAsked(null);
    }
  }
  const words = text.trim().slice(0, TEXT_LIMIT);
  const search = (next: string) => {
    setAsked(next);
    onSearch(next);
  };
  const searchAfterPause = useEffectEvent(search);
  useEffect(() => {
    if (words === q || isPaused) return;
    const timer = setTimeout(() => searchAfterPause(words), TYPING_PAUSE_MS);
    return () => clearTimeout(timer);
  }, [words, q, isPaused]);
  return (
    <Form
      role="search"
      aria-label="Test cases"
      onSubmit={() => {
        if (words !== q) search(words);
      }}
    >
      <TextField
        label="Search by key or words"
        type="search"
        name="q"
        value={text}
        maxLength={TEXT_LIMIT}
        autoComplete="off"
        onChange={(event) => setText(event.target.value)}
      />
    </Form>
  );
}

function Choices(props: Pick<Props, "filters" | "onChange"> & { label: string; name: Choice }) {
  const { label, name, filters, onChange } = props;
  const chosen = filters[name];
  return (
    <fieldset className="checks">
      <legend>{label}</legend>
      {Object.entries(CHOICES[name]).map(([value, text]) => (
        <label key={value}>
          <input
            type="checkbox"
            checked={chosen.includes(value)}
            onChange={(event) =>
              onChange({
                [name]: event.target.checked
                  ? [...chosen, value]
                  : chosen.filter((item) => item !== value),
              })
            }
          />
          {text}
        </label>
      ))}
    </fieldset>
  );
}
