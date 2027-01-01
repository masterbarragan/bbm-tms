import { useEffect, useState, type ReactNode } from "react";
import { ApiError } from "../lib/api";

/**
 * Nothing at first, then why it takes so long: free hosting sleeps when idle. Something that
 * can be slow for another reason says so in `children`.
 */
export function SlowHint({ children }: { children?: ReactNode }) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), 3000);
    return () => clearTimeout(timer);
  }, []);
  if (!slow) return null;
  return (
    <p className="muted">
      {children ?? "The server sleeps when nobody uses it. Waking it can take a minute."}
    </p>
  );
}

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <div className="state" role="status">
      <span className="spinner" aria-hidden="true" />
      <p>{label}</p>
      <SlowHint />
    </div>
  );
}

export function LoadError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  return (
    <div className="state" role="alert">
      <h2>This could not be loaded</h2>
      <p>{errorMessage(error)}</p>
      <button type="button" className="button" onClick={onRetry}>
        Try again
      </button>
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="state">
      <h2>{title}</h2>
      {children}
    </div>
  );
}

export function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong. Try again.";
}

/** The reason a form or action failed, unless every reason sits next to a field. */
export function FormError({ error, fields = [] }: { error: unknown; fields?: string[] }) {
  if (!error) return null;
  const details = error instanceof ApiError ? error.details : [];
  if (details.length > 0 && details.every((detail) => fields.includes(detail.field))) return null;
  return (
    <p className="form-error" role="alert">
      {errorMessage(error)}
    </p>
  );
}
