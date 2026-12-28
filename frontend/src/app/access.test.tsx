import { act, screen, waitFor } from "@testing-library/react";
import { expect, test } from "vitest";
import { ANA, apiError, expectAccessible, fakeApi, openApp } from "../test/app";

const BASE = "/api/v1/projects/1/members";
const project = (role: string) => ({ body: [{ id: 1, name: "Web shop", slug: "web", role }] });
const member = (role: string) => ({
  body: [{ user_id: 1, email: "ana@example.com", name: "Ana", role }],
});
const pause = () => act(() => new Promise((resolve) => setTimeout(resolve, 300)));

test("a demotion found by a refused change is explained, and the page agrees with itself", async () => {
  const { calls, handlers } = fakeApi({
    "GET /api/v1/projects": project("admin"),
    [`GET ${BASE}`]: member("admin"),
    [`POST ${BASE}`]: apiError(403, "This needs the admin role in the project."),
  });
  const { user, container } = openApp("/p/web/members", ANA);
  await user.type(await screen.findByLabelText("Email"), "bob@example.com");
  handlers["GET /api/v1/projects"] = project("qa_lead");
  handlers[`GET ${BASE}`] = member("qa_lead");
  // There before the message, or a screen reader may miss it.
  const region = screen.getAllByRole("status").find((item) => item.textContent === "");
  await user.click(screen.getByRole("button", { name: "Add member" }));

  const text = /Your role in Web shop changed from Admin to QA lead/;
  expect(await screen.findByText(text)).toBeVisible();
  expect(region).toHaveTextContent(text);
  expect(await screen.findByRole("cell", { name: "QA lead" })).toBeVisible();
  expect(screen.queryByRole("button", { name: "Add member" })).not.toBeInTheDocument();
  await waitFor(() => expect(screen.getByRole("main")).toHaveFocus());
  await expectAccessible(container);

  await pause();
  const loads = (call: string) => calls.filter((c) => c.call === call).length;
  expect(loads("GET /api/v1/projects")).toBeLessThanOrEqual(3);
  expect(loads(`GET ${BASE}`)).toBeLessThanOrEqual(3);
  await user.click(screen.getByRole("button", { name: "Dismiss" }));
  expect(screen.queryByText(text)).not.toBeInTheDocument();
});

test("a page that keeps being refused does not keep asking", async () => {
  const { calls, handlers } = fakeApi({
    "GET /api/v1/projects": project("admin"),
    [`GET ${BASE}`]: apiError(403, "No."),
    [`POST ${BASE}`]: apiError(403, "No."),
  });
  openApp("/p/web/members", ANA);
  expect(await screen.findByRole("alert")).toHaveTextContent("No.");
  handlers["GET /api/v1/projects"] = project("viewer");
  await pause();
  const before = calls.length;
  await pause();
  expect(calls).toHaveLength(before);
  expect(before).toBeLessThanOrEqual(8);
});

test("a removal is explained too, and the message ends with the session", async () => {
  const { handlers } = fakeApi({
    "GET /api/v1/projects": project("viewer"),
    [`GET ${BASE}`]: member("viewer"),
  });
  const { user, queryClient } = openApp("/p/web/members", ANA);
  await screen.findByRole("cell", { name: "Ana" });
  handlers["GET /api/v1/projects"] = { body: [] };
  handlers[`GET ${BASE}`] = apiError(404, "Project not found.");
  await act(() => queryClient.invalidateQueries({ queryKey: ["project"] }));
  expect(await screen.findByText("You are no longer a member of Web shop.")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Sign out" }));
  await screen.findByLabelText("Password");
  handlers["POST /api/v1/auth/login"] = { body: { access_token: "x", user: ANA } };
  await user.type(screen.getByLabelText("Email"), "ana@example.com");
  await user.type(screen.getByLabelText("Password"), "right{Enter}");
  await screen.findByRole("button", { name: "Sign out" });
  expect(screen.queryByText(/no longer a member/)).not.toBeInTheDocument();
});

test("a message about one project goes away on the pages of another", async () => {
  const web = { id: 1, name: "Web shop", slug: "web" };
  const app = { id: 2, name: "Mobile app", slug: "app", role: "viewer" };
  const { handlers } = fakeApi({
    "GET /api/v1/projects": { body: [{ ...web, role: "qa_lead" }, app] },
    [`GET ${BASE}`]: member("qa_lead"),
    "GET /api/v1/projects/2/members": member("viewer"),
  });
  const { user, queryClient } = openApp("/p/web/members", ANA);
  await screen.findByRole("cell", { name: "Ana" });
  handlers["GET /api/v1/projects"] = { body: [{ ...web, role: "viewer" }, app] };
  await act(() => queryClient.invalidateQueries({ queryKey: ["projects"] }));
  const text = /Your role in Web shop changed/;
  expect(await screen.findByText(text)).toBeVisible();

  await user.click(screen.getByRole("link", { name: "Projects" }));
  expect(await screen.findByRole("heading", { name: "Projects" })).toBeVisible();
  expect(screen.getByText(text)).toBeVisible();
  await user.selectOptions(screen.getByLabelText("Project"), "Mobile app");
  await waitFor(() => expect(screen.queryByText(text)).not.toBeInTheDocument());
});
