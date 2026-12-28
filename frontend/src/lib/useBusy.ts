import { useRef } from "react";

/**
 * Runs one action at a time. A second click can arrive before React has
 * disabled the button, so `isPending` alone lets a double click through.
 */
export function useBusy() {
  const busy = useRef(false);
  return (action: () => unknown) => {
    if (busy.current) return;
    busy.current = true;
    let result: unknown;
    try {
      result = action();
    } catch (error) {
      busy.current = false;
      throw error;
    }
    void Promise.resolve(result)
      .catch(() => undefined) // The mutation keeps the error, and the form shows it.
      .finally(() => {
        busy.current = false;
      });
  };
}
