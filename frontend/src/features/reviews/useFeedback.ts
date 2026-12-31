import { useCallback, useMemo, useState, type SetStateAction } from "react";
import { readDraft, removeDraft, useKeepDraft } from "../../lib/draft";
import { useProject } from "../../lib/projects";
import { useSession } from "../../lib/session";
import type { TestCase } from "../cases/api";

/** Which text someone has read. The `created_at` tells two cases with the same key apart. */
export type Read = Pick<TestCase, "key" | "version" | "created_at"> &
  Partial<Pick<TestCase, "title" | "preconditions" | "steps">>;

interface Draft extends Pick<TestCase, "version" | "created_at"> {
  text: string;
}

const isOtherCase = (item: TestCase, read: Read) => item.created_at !== read.created_at;
const isOld = (item: TestCase, read: Read) =>
  isOtherCase(item, read) || item.version !== read.version;

/**
 * A comment that is being written, and the version it is about: the one its writer had on
 * screen, also when the case changes meanwhile.
 *
 * With `follows`, the page always shows the case as it is now. Otherwise it shows `read` until
 * the reader goes on.
 */
export function useFeedback(item: TestCase, { follows }: { follows: boolean }) {
  const project = useProject();
  const [userId] = useState(useSession()?.user.id ?? 0);
  const place = `${project.id}.review.${item.key}`;
  const [draft] = useState(() => readDraft<Draft>(userId, place));
  const [text, setTypedText] = useState(draft?.text ?? "");
  const [wasMoved, setWasMoved] = useState(false);
  const [read, setRead] = useState<Read>(
    draft && (draft.version !== item.version || draft.created_at !== item.created_at)
      ? { key: item.key, version: draft.version, created_at: draft.created_at }
      : item,
  );
  const [about, setAbout] = useState(read);
  const isTyped = text.trim() !== "";
  if (follows && read !== item) setRead(item);
  // A comment that nobody has begun yet is about what is on screen.
  if (!isTyped && about !== read) setAbout(read);
  const { version, created_at } = about;
  const kept = useMemo(
    () => (isTyped ? { text, version, created_at } : null),
    [isTyped, text, version, created_at],
  );
  useKeepDraft(userId, place, kept);
  return {
    text,
    setText: (next: SetStateAction<string>) => {
      setTypedText(next);
      setWasMoved(false);
    },
    isTyped,
    /** What the reader has on screen. */
    read,
    isReadOther: isOtherCase(item, read),
    isReadOld: isOld(item, read),
    /** What the comment is about. */
    about,
    /** That case is gone, and its key belongs to a new one. */
    isAboutOther: isOtherCase(item, about),
    isAboutOld: isOld(item, about),
    /** The writer has just moved the comment to the case as it is now. */
    wasMoved: wasMoved && !isOld(item, about),
    /** The reader goes on with the case as it is now. */
    readCurrent: () => {
      setRead(item);
      // Text about a deleted case never becomes a comment on another one by itself.
      if (!isOtherCase(item, about)) setAbout(item);
    },
    /** The writer wants the comment to be about the case as it is now. */
    writeAboutCurrent: () => {
      setRead(item);
      setAbout(item);
      setWasMoved(true);
    },
    forgetDraft: useCallback(() => removeDraft(userId, place), [userId, place]),
  };
}

export type Feedback = ReturnType<typeof useFeedback>;
