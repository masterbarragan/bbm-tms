import { useSyncExternalStore } from "react";

export interface User {
  id: number;
  email: string;
  name: string;
  is_superadmin: boolean;
}

export interface Session {
  token: string;
  user: User;
}

/** "change-lost": the session expired, and the server refused a change because of it. */
type EndReason = "signed-out" | "expired" | "change-lost";

const KEY = "tms.session";
const listeners = new Set<() => void>();
let endReason: EndReason | null = null;
let expiredToken: string | null = null;

function read(): Session | null {
  try {
    return JSON.parse(sessionStorage.getItem(KEY) ?? "null") as Session | null;
  } catch {
    return null;
  }
}

let current: Session | null = read();

function set(next: Session | null, reason: EndReason | null) {
  current = next;
  endReason = reason;
  // sessionStorage survives a reload but ends with the tab, which suits a
  // short-lived token on a shared computer.
  if (next) sessionStorage.setItem(KEY, JSON.stringify(next));
  else sessionStorage.removeItem(KEY);
  for (const listener of listeners) listener();
}

export const getSession = () => current;
export const getEndReason = () => endReason;
export const startSession = (session: Session) => set(session, null);
export const clearSession = (reason: EndReason) => set(null, reason);

/**
 * The server refused `token`. Only the session that used it ends: a slow answer
 * to an old request must not sign out someone who has signed in since.
 */
export function expireSession(token: string, wasChange: boolean) {
  const reason = wasChange ? "change-lost" : "expired";
  if (current?.token === token) {
    expiredToken = token;
    set(null, reason);
  } else if (wasChange && endReason === "expired" && expiredToken === token) {
    // Loading some data was refused a moment before the change was.
    set(null, reason);
  }
}

export function subscribeSession(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export const useEndReason = () => useSyncExternalStore(subscribeSession, getEndReason);
export const useSession = () => useSyncExternalStore(subscribeSession, getSession);
