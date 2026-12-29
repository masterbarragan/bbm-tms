import { createContext, useState, type FormHTMLAttributes, type Ref } from "react";
import { ApiError } from "../lib/api";
import { useBusy } from "../lib/useBusy";
import { findProblems } from "../lib/validity";

interface FormProps extends Omit<FormHTMLAttributes<HTMLFormElement>, "onSubmit" | "noValidate"> {
  /**
   * Return the promise of the request, such as `mutation.mutateAsync(...)`.
   * Until it settles, further submits are ignored.
   */
  onSubmit: (data: FormData) => unknown;
  ref?: Ref<HTMLFormElement>;
}

interface FormState {
  /** Problems found before sending, by field name. The fields show them. */
  problems: Record<string, string>;
  /** Fields changed since the last submit. What the server said about them is out of date. */
  edited: string[];
}

export const FormContext = createContext<FormState>({ problems: {}, edited: [] });

function focusField(form: HTMLFormElement, name: string | undefined) {
  const control = name && form.elements.namedItem(name);
  if (control instanceof HTMLElement) control.focus();
}

/**
 * Use this instead of <form>. A double click never sends a request twice, and
 * `required`, `type="email"` and the like give a message that stays under the
 * field, not a browser pop-up that is easy to miss.
 */
export function Form({ onSubmit, children, ...props }: FormProps) {
  const run = useBusy();
  const [problems, setProblems] = useState<Record<string, string>>({});
  const [edited, setEdited] = useState<string[]>([]);
  return (
    <form
      {...props}
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const found = findProblems(form);
        setProblems(found);
        const [first] = Object.keys(found);
        if (first) {
          focusField(form, first);
          return;
        }
        const data = new FormData(form);
        run(() => {
          setEdited([]);
          const result = onSubmit(data);
          Promise.resolve(result).catch((error: unknown) => {
            if (error instanceof ApiError) focusField(form, error.details[0]?.field);
          });
          return result;
        });
      }}
      // Not onInput: a list sends that before its change event, and rendering in
      // between puts a controlled list back to its old value.
      onChange={(event) => {
        const { name } = event.target as unknown as HTMLInputElement;
        setEdited((names) => (names.includes(name) ? names : [...names, name]));
        if (Object.keys(problems).length === 0) return;
        const form = event.currentTarget;
        // One field can fill in another, so look again once React has done that.
        // Only fields that already have a message: do not nag about the rest.
        setTimeout(() => {
          const found = findProblems(form);
          setProblems((shown) =>
            Object.fromEntries(Object.entries(found).filter(([name]) => name in shown)),
          );
        });
      }}
    >
      <FormContext value={{ problems, edited }}>{children}</FormContext>
    </form>
  );
}
