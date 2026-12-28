import { useSyncExternalStore } from "react";
import { keepFocusInPage } from "./focus";
import { getSession, subscribeSession } from "./session";

/** One message above the page. It stays when the form that led to it goes away. */
let current: string | null = null;
const listeners = new Set<() => void>();

export function setNotice(message: string | null) {
  current = message;
  for (const listener of listeners) listener();
  keepFocusInPage();
}

subscribeSession(() => {
  if (!getSession() && current) setNotice(null);
});

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export const useNotice = () => useSyncExternalStore(subscribe, () => current);
