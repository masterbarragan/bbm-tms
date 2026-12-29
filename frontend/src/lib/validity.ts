type Control = HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement;

const isControl = (element: Element): element is Control =>
  element instanceof HTMLInputElement ||
  element instanceof HTMLTextAreaElement ||
  element instanceof HTMLSelectElement;

/** The browser skips `minLength` for a value that nobody typed, such as a suggested slug. */
const isTooShort = (control: Control): control is HTMLInputElement | HTMLTextAreaElement =>
  !(control instanceof HTMLSelectElement) &&
  control.value !== "" &&
  control.value.length < control.minLength;

/** The server trims text and then finds nothing. A password may hold spaces. */
const isBlank = (control: Control) =>
  control.required && control.type !== "password" && control.value.trim() === "";

/** The browser accepts name@example. The server wants a dot too: see Email in schemas.py. */
const isBadEmail = (control: Control) =>
  control.type === "email" &&
  control.value.trim() !== "" &&
  !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(control.value.trim());

/** `data-limit`, unlike `maxLength`, does not cut off pasted text without a word. */
const isTooLong = (control: Control) =>
  control.dataset.limit !== undefined && control.value.length > Number(control.dataset.limit);

const isWrong = (control: Control) =>
  !control.validity.valid ||
  isTooShort(control) ||
  isTooLong(control) ||
  isBlank(control) ||
  isBadEmail(control);

/** Our own words, because the browser's are in its language and disappear. */
function message(control: Control): string {
  const { validity } = control;
  if (validity.valueMissing || isBlank(control)) return "Fill in this field.";
  if (isBadEmail(control) || (validity.typeMismatch && control.type === "email")) {
    return "Enter a full email address, such as name@example.com.";
  }
  if (isTooShort(control)) return `Use at least ${control.minLength} characters.`;
  if (isTooLong(control)) {
    const limit = Number(control.dataset.limit).toLocaleString("en");
    return `Use at most ${limit} characters. This has ${control.value.length.toLocaleString("en")}.`;
  }
  if (validity.patternMismatch) {
    return control.dataset.format ?? "This does not match the format described here.";
  }
  return control.validationMessage;
}

/** What is wrong with each named field, by name, in the order of the form. */
export function findProblems(form: HTMLFormElement): Record<string, string> {
  const problems: Record<string, string> = {};
  for (const control of form.elements) {
    if (!isControl(control)) continue;
    if (control.name && isWrong(control)) problems[control.name] = message(control);
  }
  return problems;
}
