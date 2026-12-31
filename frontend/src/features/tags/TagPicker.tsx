import { useQuery } from "@tanstack/react-query";
import { useId, useState } from "react";
import { flushSync } from "react-dom";
import { TextField } from "../../components/Field";
import { useProject } from "../../lib/projects";
import { useOneClick } from "../../lib/useOneClick";
import { TAGS_PER_CASE, TAG_LENGTH, tagsQuery, withTyped } from "./api";

interface Props {
  label: string;
  hint?: string;
  /** The name of the text field. Unique in the page. */
  name: string;
  tags: string[];
  /** Typed, but not one of `tags` yet. A form counts it when it is sent: see `withTyped`. */
  text: string;
  onChange: (tags: string[], text: string) => void;
  /** Tags to suggest instead of all tags of the project. */
  suggested?: string[];
  locked?: boolean;
  required?: boolean;
  error?: unknown;
}

/** Picks tags that exist or are new. Enter, a comma or the button adds what was typed. */
export function TagPicker(props: Props) {
  const { label, hint, name, tags, text, onChange, locked = false, required, error } = props;
  const id = useId();
  const project = useProject();
  const known = useQuery({ ...tagsQuery(project), enabled: !props.suggested }).data;
  const suggested = props.suggested ?? known?.map((tag) => tag.name) ?? [];
  const [status, setStatus] = useState("");
  const [problem, setProblem] = useState<string>();
  const { changeOnce, focusNext } = useOneClick();
  const buttonId = (tag: string) => `${id}-${tag}`;

  /** Turns `typed` into tags and leaves `rest` in the field. */
  function add(typed: string, rest = "") {
    const next = withTyped(tags, typed);
    const added = next.slice(tags.length);
    if (added.some((tag) => tag.length > TAG_LENGTH)) {
      setProblem(`A tag has at most ${TAG_LENGTH} characters.`);
      return;
    }
    if (next.length > TAGS_PER_CASE) {
      setProblem(`At most ${TAGS_PER_CASE} tags are possible.`);
      return;
    }
    setProblem(undefined);
    onChange(next, rest);
    if (added.length > 0) setStatus(`${added.join(", ")} added.`);
    else if (typed.trim()) setStatus("This tag is already there.");
  }

  function type(value: string) {
    const comma = value.lastIndexOf(",");
    if (comma >= 0) {
      onChange(tags, value); // In case the part before the comma is refused.
      add(value.slice(0, comma), value.slice(comma + 1));
      return;
    }
    setProblem(undefined);
    onChange(tags, value);
  }

  function remove(tag: string) {
    const index = tags.indexOf(tag);
    const next = tags.toSpliced(index, 1);
    const neighbour = next[index] ?? next[index - 1];
    flushSync(() => {
      setProblem(undefined);
      onChange(next, text);
      setStatus(`${tag} removed.`);
    });
    focusNext(neighbour === undefined ? [name] : [buttonId(neighbour), name]);
  }

  return (
    <div className="tag-picker">
      <div className="tag-entry">
        <TextField
          label={label}
          hint={hint}
          name={name}
          value={text}
          list={`${id}-known`}
          autoComplete="off"
          autoCapitalize="none"
          data-limit={TAG_LENGTH}
          readOnly={locked}
          required={required}
          problem={problem}
          error={error}
          onChange={(event) => type(event.target.value)}
          onKeyDown={(event) => {
            if (event.key !== "Enter" || !text.trim() || event.nativeEvent.isComposing) return;
            event.preventDefault();
            if (!locked) add(text);
          }}
          // Enter never sends the form from here, also without text. Not in onKeyDown,
          // where a browser may still need it to pick from its list of suggestions.
          onKeyPress={(event) => {
            if (event.key === "Enter") event.preventDefault();
          }}
        />
        <button
          type="button"
          className="button"
          aria-disabled={locked}
          onClick={() => {
            if (locked) return;
            add(text);
            focusNext([name]);
          }}
        >
          Add <span className="visually-hidden">to {label}</span>
        </button>
      </div>
      <datalist id={`${id}-known`}>
        {suggested
          .filter((tag) => !tags.includes(tag))
          .map((tag) => (
            <option key={tag} value={tag} />
          ))}
      </datalist>
      {tags.length > 0 && (
        <ul className="tags" aria-label={`Chosen: ${label}`}>
          {tags.map((tag) => (
            <li key={tag} className="tag">
              {tag}
              <button
                type="button"
                id={buttonId(tag)}
                aria-label={`Remove ${tag}`}
                aria-disabled={locked}
                onClick={(event) => changeOnce(event, () => remove(tag))}
              >
                <span aria-hidden="true">×</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <p className="visually-hidden" role="status">
        {status}
      </p>
    </div>
  );
}
