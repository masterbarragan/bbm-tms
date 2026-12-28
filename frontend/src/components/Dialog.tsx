import { useId, useLayoutEffect, useRef, type ReactNode } from "react";
import { useBusy } from "../lib/useBusy";

interface DialogProps {
  title: string;
  onClose: () => void;
  children: ReactNode;
}

/** A native modal: the browser traps focus, closes on Escape and restores focus. */
export function Dialog({ title, onClose, children }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  // A layout effect, because focus only goes back to the opener if the dialog is
  // closed before React takes it out of the page.
  useLayoutEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
    return () => dialog?.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
    >
      <h2 id={titleId}>{title}</h2>
      {children}
    </dialog>
  );
}

interface ConfirmProps {
  title: string;
  children: ReactNode;
  action: string;
  pending: boolean;
  error?: ReactNode;
  /** Return the promise of the request, so a double click confirms only once. */
  onConfirm: () => unknown;
  onClose: () => void;
}

export function ConfirmDialog(props: ConfirmProps) {
  const run = useBusy();
  return (
    <Dialog title={props.title} onClose={props.onClose}>
      {props.children}
      {props.error}
      <div className="actions">
        <button type="button" className="button" onClick={props.onClose}>
          Cancel
        </button>
        <button
          type="button"
          className="button danger"
          disabled={props.pending}
          onClick={() => run(props.onConfirm)}
        >
          {props.action}
        </button>
      </div>
    </Dialog>
  );
}
