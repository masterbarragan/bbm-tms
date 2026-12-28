import { expect, test } from "vitest";
import { clearSession, expireSession, getEndReason, getSession, startSession } from "./session";

const user = { id: 1, email: "ana@example.com", name: "Ana", is_superadmin: false };

test("a late refusal from an older session does not change what sign-in says", () => {
  startSession({ token: "old", user });
  clearSession("signed-out");
  startSession({ token: "new", user });
  expireSession("old", true);
  expect(getSession()?.token).toBe("new");

  expireSession("new", false);
  expireSession("old", true);
  expect(getEndReason()).toBe("expired");
  expireSession("new", true);
  expect(getEndReason()).toBe("change-lost");
});
