import { useId, useRef, useState } from "react";
import { SelectField } from "../../components/Field";
import { SearchField } from "../../components/SearchField";
import { keepFocusInPage } from "../../lib/focus";
import { TagPicker } from "../tags/TagPicker";
import { withTyped } from "../tags/api";
import {
  CHOICES,
  SORT_LABELS,
  countChosen,
  type Choice,
  type Filters,
} from "./filters";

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
        <SearchField
          key={cleared}
          what="Test cases"
          label="Search by key or words"
          q={filters.q}
          isPaused={isPaused}
          onSearch={(q) => onChange({ q })}
        />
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
