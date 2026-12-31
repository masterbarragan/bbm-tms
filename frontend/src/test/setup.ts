import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterAll, afterEach, vi } from "vitest";
import { clearSession } from "../lib/session";

// jsdom has <dialog> but not what browsers do with it: it opens with the focus on the
// first thing inside that can take it, the focus goes back to where it was before, and
// Escape asks the topmost dialog to close.
const FOCUSABLE =
  "a[href], button:enabled, input:enabled, select:enabled, textarea:enabled, [tabindex]";
const openers = new WeakMap<HTMLDialogElement, Element | null>();
HTMLDialogElement.prototype.showModal = function () {
  openers.set(this, document.activeElement);
  this.open = true;
  this.querySelector<HTMLElement>(FOCUSABLE)?.focus();
};
HTMLDialogElement.prototype.close = function () {
  if (!this.open) return;
  this.open = false;
  const opener = openers.get(this);
  if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
};
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || event.defaultPrevented) return;
  const dialog = [...document.querySelectorAll("dialog")].filter((item) => item.open).at(-1);
  if (dialog?.dispatchEvent(new Event("cancel", { cancelable: true }))) dialog.close();
});

// jsdom does not lay out pages, so it cannot scroll them.
window.scrollTo = () => undefined;
Element.prototype.scrollIntoView = () => undefined;

afterEach(() => {
  cleanup();
  clearSession("signed-out");
  sessionStorage.clear();
  localStorage.clear();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

// Signing out above still moves the focus 100 ms later (`keepFocusInPage`). After the
// last test of a file the page would be gone by then, so wait until it has run.
afterAll(() => new Promise((resolve) => setTimeout(resolve, 150)));
