import { useSyncExternalStore } from "react";
import { keepFocusInPage } from "./focus";
import { getSession, subscribeSession } from "./session";

/** One message above the page. It stays when the form that led to it goes away. */
let current: string | null = null;
let isAboutPage = false;
const listeners = new Set<() => void>();

export function setNotice(message: string | null) {
  current = message;
  isAboutPage = false;
  for (const listener of listeners) listener();
  keepFocusInPage();
}

/**
 * A message that only fits the page on screen, such as "saved". It goes when the
 * user leaves that page. Call it after going there.
 */
export function setPageNotice(message: string) {
  setNotice(message);
  isAboutPage = true;
}

/** For leaving the page, and for a change that makes its message wrong. Other messages stay. */
export function clearPageNotice() {
  if (!isAboutPage) return;
  current = null;
  isAboutPage = false;
  for (const listener of listeners) listener();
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
