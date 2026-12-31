import { useMutation } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { FormError } from "../../components/states";
import { request } from "../../lib/api";
import { useProject } from "../../lib/projects";
import { useBusy } from "../../lib/useBusy";
import type { Base } from "./EditorPage";
import { casesUrl, detailLabel, type Detail, type TestCase } from "./api";

interface Props {
  /** The case as it is now on the server. */
  theirs: TestCase;
  /** Details that were changed, and that the user had left alone. The form has the new values. */
  followed: Detail[];
  /** Details that both changed. Saving puts `mine` in place of theirs. */
  replaced: Detail[];
  /** Names of shared steps that got other text. The form has it already. */
  refreshed: string[];
  mine: Pick<TestCase, Detail>;
  /** What the user started from. */
  base: Base | null;
  onReplace: () => void;
  /** `onlyArchived`: nothing else happened to the case, so saving is safe again. */
  onRestored: (restored: TestCase, onlyArchived: boolean) => void;
}

/** Shown in the form when someone else changed the case first. Nothing typed is lost. */
export function ConflictPanel(props: Props) {
  const { theirs, followed, replaced, refreshed, mine, base, onReplace, onRestored } = props;
  // Deleted and created again with the same key.
  const isOther = base !== null && theirs.created_at !== base.created_at;
  const project = useProject();
  const heading = useRef<HTMLHeadingElement>(null);
  const run = useBusy();
  useEffect(() => heading.current?.focus(), [theirs]);
  const restore = useMutation({
    mutationFn: () =>
      request<TestCase>(`${casesUrl(project, theirs.key)}/restore`, { method: "POST" }),
    onSuccess: (restored) =>
      onRestored(
        restored,
        base !== null &&
          restored.created_at === base.created_at &&
          theirs.revision === base.revision + 1 &&
          restored.revision === base.revision + 2,
      ),
  });
  return (
    <section className="card conflict" aria-labelledby="conflict">
      <h2 id="conflict" ref={heading} tabIndex={-1}>
        {isOther
          ? `${theirs.key} was deleted after you opened it, and is now another test case by ${theirs.created_by}`
          : `${theirs.updated_by} ${theirs.is_archived ? "archived" : "changed"} this test case after you opened it`}
      </h2>
      <p>
        Your text is still here and is not saved yet.{" "}
        {theirs.is_archived
          ? "An archived test case has to be restored before you can save."
          : "Look at the latest version first. If you replace it, your title, preconditions and steps are saved on top, and the latest ones stay in the version history."}
      </p>
      {(replaced.length > 0 || followed.length > 0 || refreshed.length > 0) && (
        <ul>
          {replaced.map((name) => (
            <li key={name}>
              {name === "tags" ? "The tags were" : `The ${name} was`} set to{" "}
              <strong>{detailLabel(theirs, name)}</strong>, and{" "}
              {name === "tags" ? "yours are" : "yours is"} <strong>{detailLabel(mine, name)}</strong>.{" "}
              {name === "tags" ? "Yours replace them" : "Yours replaces it"}, and the version history
              does not show that.
            </li>
          ))}
          {followed.map((name) => (
            <li key={name}>
              {name === "tags" ? "The tags were" : `The ${name} was`} set to{" "}
              <strong>{detailLabel(theirs, name)}</strong>. You had not changed{" "}
              {name === "tags" ? "them, so they stay" : "it, so it stays"} that way unless you change{" "}
              {name === "tags" ? "them" : "it"} now.
            </li>
          ))}
          {refreshed.map((name) => (
            <li key={name}>
              The shared step <strong>{name}</strong> has new text. Your steps show it already, and
              it stays that way when you save.
            </li>
          ))}
        </ul>
      )}
      <FormError error={restore.error} />
      <div className="step-actions">
        <a
          className="button"
          href={`/p/${project.slug}/cases/${theirs.key}`}
          target="_blank"
          // Without this the new tab does not know who is signed in here.
          rel="opener"
        >
          Open the latest version <span className="visually-hidden">in a new tab</span>
        </a>
        {theirs.is_archived ? (
          <button
            type="button"
            className="button"
            aria-disabled={restore.isPending}
            onClick={() => run(() => restore.mutateAsync())}
          >
            Restore
          </button>
        ) : (
          <button type="button" className="button danger" onClick={onReplace}>
            Replace with mine
          </button>
        )}
      </div>
    </section>
  );
}
