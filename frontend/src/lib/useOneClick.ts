import { useEffect, useRef, type MouseEvent } from "react";

// Such buttons are never really disabled. The second click of a double click can
// land on one, and a disabled button swallows it: the guard below would not see
// it, and the focus would be lost.
const isOff = (control: HTMLElement) => control.getAttribute("aria-disabled") === "true";

const DOUBLE_CLICK_MS = 500;
const SAME_PLACE_PX = 5;
/** Two taps of a finger are never as close. Buttons are further apart than this. */
const SAME_TAP_PX = 30;

/** Focuses the first of these ids or names that can take it. */
function focusFirst(targets: string[]) {
  for (const target of targets) {
    const control = document.getElementById(target) ?? document.getElementsByName(target)[0];
    if (control && !isOff(control)) {
      control.focus();
      return;
    }
  }
}

/**
 * For buttons that add, move or remove items in a list. A double click changes
 * the list once. Its items move and the page scrolls under the pointer, so the
 * second click can hit another item, and even Save. That is why this looks at
 * every click in the page before anything reacts to it. Not every browser counts
 * a click on another button as the second one, so the time decides as well.
 */
export function useOneClick() {
  const lastFocus = useRef<string[]>([]);
  /** The last click, if it changed the list. */
  const lastClick = useRef<{ time: number; x: number; y: number } | null>(null);

  useEffect(() => {
    function stopRepeat(event: globalThis.MouseEvent) {
      const last = lastClick.current;
      const { detail, timeStamp: time, clientX: x, clientY: y } = event;
      const isTouch = (event as Partial<PointerEvent>).pointerType === "touch";
      const isRepeat =
        last !== null &&
        detail > 0 && // 0 is a click by keyboard. Each of those is meant.
        Math.hypot(x - last.x, y - last.y) < (isTouch ? SAME_TAP_PX : SAME_PLACE_PX) &&
        (detail > 1 || time - last.time < DOUBLE_CLICK_MS);
      lastClick.current = isRepeat ? { time, x, y } : null;
      if (!isRepeat) return;
      event.preventDefault();
      event.stopPropagation();
      // The press took the focus along to the wrong place.
      focusFirst(lastFocus.current);
    }
    window.addEventListener("click", stopRepeat, true);
    return () => window.removeEventListener("click", stopRepeat, true);
  }, []);

  return {
    changeOnce(event: MouseEvent<HTMLElement>, action: () => void) {
      if (isOff(event.currentTarget)) return;
      if (event.detail > 0) {
        lastClick.current = { time: event.timeStamp, x: event.clientX, y: event.clientY };
      }
      action();
    },
    /** Call it when the changed list is on the page, with ids or names in order of preference. */
    focusNext(targets: string[]) {
      lastFocus.current = targets;
      focusFirst(targets);
    },
  };
}
