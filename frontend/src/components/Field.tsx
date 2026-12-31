import { use, useEffect, useId, useRef, useState, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";
import { ApiError } from "../lib/api";
import { FormContext } from "./Form";

interface Common {
  label: string;
  name: string;
  hint?: string;
  /** The form's last error. The field shows the part that is about it. */
  error?: unknown;
  /** Something this field found wrong itself. */
  problem?: string;
}

/** Splits our own props from the ones that belong on the control. */
function useField<P extends Common>({ label, hint, error, problem: ownProblem, ...rest }: P) {
  const id = useId();
  const { problems, edited } = use(FormContext);
  const serverProblem =
    error instanceof ApiError && !edited.includes(rest.name)
      ? error.details.find((detail) => detail.field === rest.name)?.message
      : undefined;
  const problem = ownProblem ?? problems[rest.name] ?? serverProblem;
  const describedBy =
    [hint && `${id}-hint`, problem && `${id}-error`].filter(Boolean).join(" ") || undefined;
  return {
    wrapper: { id, label, hint, problem },
    control: {
      ...rest,
      id,
      "aria-describedby": describedBy,
      "aria-invalid": problem ? true : undefined,
    },
  };
}

function Wrapper(props: { id: string; label: string; hint?: string; problem?: string; children: ReactNode }) {
  return (
    <div className="field">
      <label htmlFor={props.id}>{props.label}</label>
      {props.children}
      {props.hint && (
        <p className="hint" id={`${props.id}-hint`}>
          {props.hint}
        </p>
      )}
      {props.problem && (
        <p className="field-error" id={`${props.id}-error`} role="alert">
          {props.problem}
        </p>
      )}
    </div>
  );
}

export function TextField(props: Common & InputHTMLAttributes<HTMLInputElement>) {
  const { wrapper, control } = useField(props);
  return (
    <Wrapper {...wrapper}>
      <input {...control} />
    </Wrapper>
  );
}

/** For text of several lines. It grows with what is typed. */
export function TextAreaField(props: Common & TextareaHTMLAttributes<HTMLTextAreaElement>) {
  const { wrapper, control } = useField(props);
  return (
    <Wrapper {...wrapper}>
      <textarea rows={2} {...control} />
    </Wrapper>
  );
}

/** A password that can be shown, to check what was typed. */
export function NewPasswordField(props: Common & InputHTMLAttributes<HTMLInputElement>) {
  const { wrapper, control } = useField(props);
  const [shown, setShown] = useState(false);
  // Null until the first click, so nothing is announced before that.
  const [status, setStatus] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  // Hidden again when sent, so no browser remembers it as ordinary text.
  useEffect(() => {
    const form = input.current?.form;
    const hide = () => setShown(false);
    form?.addEventListener("submit", hide);
    return () => form?.removeEventListener("submit", hide);
  }, []);
  return (
    <Wrapper {...wrapper}>
      <div className="password">
        <input
          {...control}
          ref={input}
          type={shown ? "text" : "password"}
          autoComplete="new-password"
          // Some browsers send visible text away to check its spelling.
          spellCheck={false}
          autoCapitalize="none"
        />
        <button
          type="button"
          className="button"
          aria-controls={wrapper.id}
          aria-label={shown ? "Hide password" : "Show password"}
          onClick={() => {
            setShown(!shown);
            setStatus(shown ? "The password is hidden." : "The password is shown.");
          }}
        >
          {shown ? "Hide" : "Show"}
        </button>
      </div>
      <span className="visually-hidden" role="status">
        {status}
      </span>
    </Wrapper>
  );
}

export function SelectField(props: Common & SelectHTMLAttributes<HTMLSelectElement>) {
  const { wrapper, control } = useField(props);
  return (
    <Wrapper {...wrapper}>
      <select {...control} />
    </Wrapper>
  );
}
