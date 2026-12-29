import { useCallback, useEffect, useState, type ReactNode } from "react";
import { useBlocker, type BlockerFunction } from "react-router";
import { ConfirmDialog } from "./Dialog";
import { useLeaveGuard } from "../lib/leaveGuard";
import { getSession } from "../lib/session";

// An expired session must reach the sign-in page without a question.
const isLeaving: BlockerFunction = ({ currentLocation, nextLocation }) =>
  getSession() !== null && currentLocation.pathname !== nextLocation.pathname;

/**
 * While this is on the page, it asks before the user leaves: to another page or
 * project, by signing out, or by reloading or closing the tab. For the last two
 * the browser shows its own words. Render at most one.
 */
export function ConfirmLeave(props: {
  title: string;
  children: ReactNode;
  /** Called when the user agrees to leave, just before it happens. */
  onLeave?: () => void;
}) {
  const blocker = useBlocker(isLeaving);
  const [leave, setLeave] = useState<(() => void) | null>(null);
  useLeaveGuard(useCallback((next: () => void) => setLeave(() => next), []));
  useEffect(() => {
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, []);

  if (!leave && blocker.state !== "blocked") return null;
  return (
    <ConfirmDialog
      title={props.title}
      action="Leave"
      pending={false}
      onConfirm={() => {
        props.onLeave?.();
        if (leave) leave();
        else blocker.proceed?.();
      }}
      onClose={() => {
        setLeave(null);
        blocker.reset?.();
      }}
    >
      {props.children}
    </ConfirmDialog>
  );
}
