import { screen, waitFor } from "@testing-library/react";
import { expect, test } from "vitest";
import { ROOT, apiError, expectAccessible, fakeApi, openApp } from "../test/app";

const loginCalls = (calls: { call: string }[]) =>
  calls.filter(({ call }) => call === "POST /api/v1/auth/login");

test("an empty sign-in says what is missing, and the message stays until it is fixed", async () => {
  const { calls } = fakeApi({ "POST /api/v1/auth/login": "never" });
  const { user, container } = openApp("/login");
  await user.click(await screen.findByRole("button", { name: "Sign in" }));

  const email = screen.getByLabelText("Email");
  const password = screen.getByLabelText("Password");
  expect(email).toHaveAccessibleDescription("Fill in this field.");
  expect(password).toHaveAccessibleDescription("Fill in this field.");
  expect(email).toHaveFocus();
  expect(email).toBeInvalid();
  await expectAccessible(container);

  await user.type(email, "admin");
  await waitFor(() =>
    expect(email).toHaveAccessibleDescription("Enter a full email address, such as name@example.com."),
  );
  await user.type(email, "@example.com");
  await waitFor(() => expect(email).not.toHaveAccessibleDescription());
  expect(password).toHaveAccessibleDescription("Fill in this field.");
  expect(loginCalls(calls)).toHaveLength(0);

  await user.type(password, "secret{Enter}");
  expect(loginCalls(calls)).toHaveLength(1);
});

test("typing does not bring up messages before the first submit", async () => {
  fakeApi({});
  const { user } = openApp("/login");
  await user.type(await screen.findByLabelText("Email"), "admin");
  await user.tab();
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});

test("a field that another one fills in loses its message too", async () => {
  fakeApi({ "GET /api/v1/projects": { body: [] } });
  const { user } = openApp("/projects", ROOT);
  await user.click(await screen.findByRole("button", { name: "New project" }));
  await user.click(screen.getByRole("button", { name: "Create project" }));
  expect(screen.getAllByText("Fill in this field.")).toHaveLength(2);

  await user.type(screen.getByLabelText("Name"), "Web shop");
  await waitFor(() => expect(screen.queryByText("Fill in this field.")).not.toBeInTheDocument());

  await user.clear(screen.getByLabelText("Slug"));
  await user.type(screen.getByLabelText("Slug"), "Web_Shop{Enter}");
  expect(screen.getByLabelText("Slug")).toHaveAccessibleDescription(
    /Use small letters, numbers and single hyphens, such as web-shop\./,
  );
  expect(screen.getByLabelText("Slug")).toHaveFocus();
});

test("a password that is too short says how long it must be", async () => {
  const { calls } = fakeApi({
    "GET /api/v1/projects": { body: [] },
    "GET /api/v1/users": { body: [ROOT] },
  });
  const { user } = openApp("/users", ROOT);
  await user.click(await screen.findByRole("button", { name: "New user" }));
  await user.type(screen.getByLabelText("Name"), "Leo");
  await user.type(screen.getByLabelText("Email"), "leo@example.com");
  await user.type(screen.getByLabelText("Password"), "short{Enter}");
  expect(await screen.findByText("Use at least 12 characters.")).toBeVisible();
  expect(calls.some(({ call }) => call.startsWith("POST"))).toBe(false);
});

test("what the server says about a field gets the focus, and goes once the field changes", async () => {
  const text = "This name is reserved.";
  fakeApi({
    "GET /api/v1/projects": { body: [] },
    "GET /api/v1/users": { body: [ROOT] },
    "POST /api/v1/users": apiError(422, "Check the form.", [{ field: "name", message: text }]),
  });
  const { user } = openApp("/users", ROOT);
  await user.click(await screen.findByRole("button", { name: "New user" }));
  const name = screen.getByLabelText("Name");
  await user.type(name, "Leo");
  await user.type(screen.getByLabelText("Email"), "leo@example.com");
  await user.type(screen.getByLabelText("Password"), "a long password{Enter}");
  expect(await screen.findByText(text)).toBeVisible();
  expect(name).toHaveFocus();
  await user.type(name, "n");
  expect(screen.queryByText(text)).not.toBeInTheDocument();
  await user.keyboard("{Enter}");
  expect(await screen.findByText(text)).toBeVisible();
});
