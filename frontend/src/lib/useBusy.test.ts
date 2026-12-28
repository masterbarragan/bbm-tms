import { renderHook } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { useBusy } from "./useBusy";

test("an action that throws at once does not block the next one", () => {
  const { result } = renderHook(() => useBusy());
  expect(() =>
    result.current(() => {
      throw new Error("broken");
    }),
  ).toThrow("broken");
  const next = vi.fn();
  result.current(next);
  expect(next).toHaveBeenCalledOnce();
});

test("an action that fails later does not block the next one", async () => {
  const { result } = renderHook(() => useBusy());
  result.current(() => Promise.reject(new Error("refused")));
  const next = vi.fn();
  result.current(next);
  expect(next).not.toHaveBeenCalled();
  await vi.waitFor(() => {
    result.current(next);
    expect(next).toHaveBeenCalledOnce();
  });
});
