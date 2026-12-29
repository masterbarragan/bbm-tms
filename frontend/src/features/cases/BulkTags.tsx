import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { Dialog } from "../../components/Dialog";
import { Form } from "../../components/Form";
import { FormError } from "../../components/states";
import { ApiError, request } from "../../lib/api";
import { keepFocusInPage } from "../../lib/focus";
import { setPageNotice } from "../../lib/notice";
import { useProject } from "../../lib/projects";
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

interface Props {
  selected: CaseSummary[];
  onClear: () => void;
}

/** Below the list, so that the rows stay where they are when it appears. */
export function BulkBar({ selected, onClear }: Props) {
  const [open, setOpen] = useState(false);
  const isTooMany = selected.length > MOST;
  const clear = () => {
    onClear();
    keepFocusInPage();
  };
  return (
    <section className="card bulk-bar" aria-label="Selected test cases">
      <p role="status">
        {count(selected.length)} selected.
        {isTooMany && ` At most ${MOST} can change at once.`}
      </p>
      <button
        type="button"
        className="button primary"
        aria-disabled={isTooMany}
        onClick={() => !isTooMany && setOpen(true)}
      >
        Change tags
      </button>
      <button type="button" className="button" onClick={clear}>
        Clear selection
      </button>
      {open && (
        <BulkDialog selected={selected} onClose={() => setOpen(false)} onDone={clear} />
      )}
    </section>
  );
}

function BulkDialog({ selected, onClose, onDone }: { selected: CaseSummary[]; onClose: () => void; onDone: () => void }) {
  const project = useProject();
  const cases = useUpdateCases();
  // What the user saw when opening this, whatever a reload changes behind it.
  const [keys] = useState(() => selected.map((item) => item.key));
  const [present] = useState(() => [...new Set(selected.flatMap((item) => item.tags))].sort());
  const [add, setAdd] = useState({ tags: [] as string[], text: "" });
  const [remove, setRemove] = useState({ tags: [] as string[], text: "" });
  const added = withTyped(add.tags, add.text);
  const removed = withTyped(remove.tags, remove.text);
  const save = useMutation({
    mutationFn: async () => {
      try {
        return await request<{ changed: number; unchanged: number }>(`${casesUrl(project)}/bulk-tags`, {
          method: "POST",
          body: { keys, add: added, remove: removed },
        });
      } catch (error) {
        if (!(error instanceof ApiError)) throw error;
        // The server counts the tags. Here they share one field.
        const details = error.details.map((item) => ({ ...item, field: item.field.replace(/\.\d+$/, "") }));
        throw new ApiError(error.status, error.code, error.message, details);
      }
    },
    onSuccess: (result) => {
      cases.tagged(keys, added, removed);
      onClose();
      onDone();
      setPageNotice(resultMessage(result));
    },
    // One of them may be archived or gone by now.
    onError: () => cases.reloadAll(),
  });
  return (
    <Dialog title={`Change tags of ${count(keys.length)}`} onClose={onClose}>
      <Form onSubmit={() => save.mutateAsync()}>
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
        <div className="actions">
          <button type="button" className="button" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="button primary" aria-disabled={save.isPending}>
            {save.isPending ? "Changing" : "Change tags"}
          </button>
        </div>
      </Form>
    </Dialog>
  );
}
