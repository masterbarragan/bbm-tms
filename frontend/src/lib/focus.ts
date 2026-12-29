/**
 * After a control removed itself, keep keyboard users in the page, not at its
 * top: on `preferred` if that is still there, otherwise on the main area.
 */
export function keepFocusInPage(preferred?: HTMLElement | null) {
  // Refetched rows render a moment after the request ends, so wait for that.
  setTimeout(() => {
    if (document.activeElement && document.activeElement !== document.body) return;
    const target = preferred?.isConnected ? preferred : document.getElementById("main");
    target?.focus();
  }, 100);
}

/** For a page that just opened at its top. Focus alone would scroll past the top bar. */
export function focusMain() {
  document.getElementById("main")?.focus({ preventScroll: true });
}
