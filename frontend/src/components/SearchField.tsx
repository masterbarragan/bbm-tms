import { useEffect, useEffectEvent, useState } from "react";
import { TextField } from "./Field";
import { Form } from "./Form";
import { SEARCH_LIMIT } from "../lib/formats";

const TYPING_PAUSE_MS = 300;

/** Searches when the typing pauses, or at once with Enter. */
export function SearchField(props: {
  /** What is searched, for the name of the search region. */
  what: string;
  label: string;
  q: string;
  isPaused?: boolean;
  onSearch: (q: string) => void;
}) {
  const { what, label, q, isPaused = false, onSearch } = props;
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
  const words = text.trim().slice(0, SEARCH_LIMIT);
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
      aria-label={what}
      onSubmit={() => {
        if (words !== q) search(words);
      }}
    >
      <TextField
        label={label}
        type="search"
        name="q"
        value={text}
        maxLength={SEARCH_LIMIT}
        autoComplete="off"
        onChange={(event) => setText(event.target.value)}
      />
    </Form>
  );
}
