import { expect, test } from "vitest";
import { findProblems } from "./validity";

test("values the server would refuse get a plain message first", () => {
  const form = document.createElement("form");
  form.innerHTML = `<input name="name" required value="   ">
    <input name="email" type="email" required value="kay@example">
    <input name="other" type="email" value=" ">
    <input name="good" type="email" value="kay@example.com">
    <input name="password" type="password" required value="   ">`;
  expect(findProblems(form)).toEqual({
    name: "Fill in this field.",
    email: "Enter a full email address, such as name@example.com.",
  });
});

test("text areas are checked like other fields", () => {
  const form = document.createElement("form");
  form.innerHTML = `<textarea name="steps" required></textarea>
    <textarea name="notes" minlength="5">abc</textarea>
    <textarea name="fine">x</textarea>`;
  expect(findProblems(form)).toEqual({
    steps: "Fill in this field.",
    notes: "Use at least 5 characters.",
  });
});
