import { useEffect } from "react";

/** Asks the user, and calls `leave` if they agree. */
type Guard = (leave: () => void) => void;

let guard: Guard | null = null;

/** For leaving without going to another address first, such as signing out. */
export function leavePage(leave: () => void) {
  if (guard) guard(leave);
  else leave();
}

export function useLeaveGuard(ask: Guard) {
  useEffect(() => {
    guard = ask;
    return () => {
      guard = null;
    };
  }, [ask]);
}
