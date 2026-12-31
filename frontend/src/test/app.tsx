import { render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { createMemoryRouter } from "react-router";
import { expect, vi } from "vitest";
import { App, routes } from "../app/App";
import { createQueryClient } from "../lib/queryClient";
import { startSession, type User } from "../lib/session";

export const ANA: User = { id: 1, email: "ana@example.com", name: "Ana", is_superadmin: false };
export const ROOT: User = { id: 9, email: "root@example.com", name: "Root", is_superadmin: true };

type Reply = { status?: number; body?: unknown } | "offline" | "never";
type Handler = Reply | ((body: unknown) => Reply | Promise<Reply>);

export const apiError = (
  status: number,
  message: string,
  details: unknown[] = [],
  code = "test",
) => ({ status, body: { error: { code, message, details } } });

/** The `review` of a case that nobody submitted. */
export const NOT_REVIEWED = {
  status: "none",
  approved_version: null,
  approved_by: null,
  approved_at: null,
  approved_by_author: false,
  submitted_by: null,
  submitted_at: null,
  has_history: false,
};

/** Reviews are part of every project page and every case. Tests about other things have none. */
const NO_REVIEWS: [RegExp, unknown][] = [
  [/^GET .*\/reviews\/queue\?limit=(1|50)$/, { items: [], total: 0, next_cursor: null }],
  [/^GET .*\/test-cases\/[^/]+\/reviews$/, []],
];

/** Replaces fetch. Keys look like "GET /api/v1/projects". Unknown calls fail the test. */
export function fakeApi(handlers: Record<string, Handler>) {
  const all: Record<string, Handler> = { "GET /health": { body: { status: "ok" } }, ...handlers };
  const calls: { call: string; body: unknown; token: string | undefined }[] = [];
  vi.stubGlobal("fetch", async (url: string, init: RequestInit = {}) => {
    const call = `${init.method ?? "GET"} ${url.replace("http://api.test", "")}`;
    const body: unknown = init.body ? JSON.parse(init.body as string) : undefined;
    const headers = init.headers as Record<string, string> | undefined;
    const none = NO_REVIEWS.find(([pattern]) => pattern.test(call));
    if (none && !(call in all)) return new Response(JSON.stringify(none[1]));
    calls.push({ call, body, token: headers?.Authorization });
    // Ends a request loop, so the test that caused it fails instead of hanging.
    if (calls.length > 100) return new Promise<Response>(() => undefined);
    const handler = all[call];
    if (handler === undefined) throw new Error(`No fake answer for ${call}`);
    const reply = typeof handler === "function" ? await handler(body) : handler;
    if (reply === "offline") throw new TypeError("Failed to fetch");
    if (reply === "never") return new Promise<Response>(() => undefined);
    const status = reply.status ?? 200;
    return new Response(status === 204 ? null : JSON.stringify(reply.body), { status });
  });
  return { calls, handlers: all };
}

export function openApp(path: string, user?: User) {
  if (user) startSession({ token: `token-of-${user.name}`, user });
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const queryClient = createQueryClient();
  const view = render(<App queryClient={queryClient} router={router} />);
  return { ...view, router, queryClient, user: userEvent.setup() };
}

export async function expectAccessible(container: Element) {
  // jsdom does not lay pages out, so contrast is checked in contrast.test.ts.
  const { violations } = await axe.run(container, { rules: { "color-contrast": { enabled: false } } });
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.html).join(" ")}`)).toEqual([]);
}
