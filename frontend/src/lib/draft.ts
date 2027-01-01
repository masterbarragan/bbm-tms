import { useEffect } from "react";
import { getEndReason, getSession, subscribeSession } from "./session";

/**
 * Text that was not saved when the session expired. It waits in this tab for
 * the same user to sign in again. Signing out removes that user's drafts.
 */
const PREFIX = "tms.draft.";
const storageKey = (userId: number, place: string) => `${PREFIX}${userId}.${place}`;

function removeAll(prefix: string) {
  for (const key of Object.keys(sessionStorage)) {
    if (key.startsWith(prefix)) sessionStorage.removeItem(key);
  }
}

// A page opened in a new tab starts with a copy of this tab's storage, so that
// the user is signed in there. The drafts stay in the tab they were typed in.
if (window.opener && window.history.length === 1) removeAll(PREFIX);

let lastUserId = getSession()?.user.id;
let keptText = false;
subscribeSession(() => {
  const session = getSession();
  if (session) {
    lastUserId = session.user.id;
    keptText = false;
  } else if (getEndReason() === "signed-out" && lastUserId !== undefined) {
    removeAll(`${PREFIX}${lastUserId}.`);
  }
});

/** The session that just expired left text behind, so nothing has to be typed again. */
export const wasTextKept = () => keptText;

export function readDraft<T>(userId: number, place: string): T | null {
  try {
    return JSON.parse(sessionStorage.getItem(storageKey(userId, place)) ?? "null") as T | null;
  } catch {
    return null;
  }
}

export const removeDraft = (userId: number, place: string) =>
  sessionStorage.removeItem(storageKey(userId, place));

/**
 * Keeps `draft` if the session expires while this is on the page. Null means
 * that nothing is unsaved, so text kept earlier is removed too. A `smaller` one is kept
 * when `draft` does not fit, so that the page can say what is missing.
 */
export function useKeepDraft(
  userId: number,
  place: string,
  draft: unknown,
  smaller: unknown = null,
) {
  useEffect(() => {
    if (draft === null) {
      removeDraft(userId, place);
      return;
    }
    return subscribeSession(() => {
      if (getSession() || getEndReason() === "signed-out") return;
      try {
        sessionStorage.setItem(storageKey(userId, place), JSON.stringify(draft));
        keptText = true;
      } catch {
        // The storage is full. There is nowhere else to keep it.
        removeDraft(userId, place);
        if (smaller === null) return;
        try {
          sessionStorage.setItem(storageKey(userId, place), JSON.stringify(smaller));
        } catch {
          // Not even this fits.
        }
      }
    });
  }, [userId, place, draft, smaller]);
}
