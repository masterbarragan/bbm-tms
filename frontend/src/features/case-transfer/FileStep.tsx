import { useId, useRef, useState } from "react";
import { FormError } from "../../components/states";
import { ApiError } from "../../lib/api";
import { SendingHint } from "./SendingHint";
import { useBusy } from "../../lib/useBusy";
import { SeparatorField, usualSeparator } from "./SeparatorField";
import { FileProblem, saveSample } from "./files";

export function FileStep(props: {
  /** The file from before, after going back. */
  current: string | undefined;
  isReading: boolean;
  error: Error | null;
  onChoose: (file: File) => Promise<unknown>;
  onContinue: () => unknown;
}) {
  const { current, isReading, error, onChoose, onContinue } = props;
  const id = useId();
  const last = useRef<File>(null);
  const run = useBusy();
  const [separator, setSeparator] = useState(usualSeparator);
  const choose = (file: File) => {
    last.current = file;
    run(() => onChoose(file));
  };
  return (
    <div className="wizard-step">
      <p>
        A CSV file from a spreadsheet, Zephyr, Qase or another tool, or a CSV or JSON file that was
        exported here. It can have up to 5 MB, 5,000 test cases and 50,000 steps. Save an Excel file as CSV
        first.
      </p>
      <p>
        Both ways to write steps work: one row for each step, or all steps numbered in one cell.
        Nothing changes before you have seen a preview.
      </p>
      <SeparatorField
        value={separator}
        onChange={setSeparator}
        purpose="Only for the sample file. Your own file can have either."
      />
      <div>
        <button type="button" className="button subtle" onClick={() => saveSample(separator)}>
          Download a sample file
        </button>
      </div>
      <div className="field">
        <label htmlFor={id}>{current ? "Another file" : "File"}</label>
        <input
          id={id}
          type="file"
          accept=".csv,.tsv,.txt,.json,text/csv,application/json"
          aria-describedby={error ? `${id}-error` : undefined}
          aria-invalid={error ? true : undefined}
          onClick={(event) => {
            // Not `disabled`, which would lose the focus.
            if (isReading) event.preventDefault();
          }}
          onChange={(event) => {
            const [file] = event.target.files ?? [];
            // Emptied, so that the same file can be chosen again after a correction.
            event.target.value = "";
            if (file) choose(file);
          }}
        />
      </div>
      {isReading && (
        <div className="updating" role="status">
          <span className="spinner" aria-hidden="true" />
          <p>Reading the file</p>
          <SendingHint />
        </div>
      )}
      {error && !isReading && (
        <div id={`${id}-error`}>
          {error instanceof FileProblem ? (
            <p className="form-error" role="alert">
              {error.message}
            </p>
          ) : (
            <FormError error={error} />
          )}
          {!(error instanceof FileProblem) && isWorthRepeating(error) && (
            <button
              type="button"
              className="button"
              onClick={() => (last.current ? choose(last.current) : run(async () => onContinue()))}
            >
              Try again
            </button>
          )}
        </div>
      )}
      {current && !isReading && (
        <div className="form-actions">
          <button type="button" className="button primary" onClick={() => run(async () => onContinue())}>
            Go on with {current}
          </button>
        </div>
      )}
    </div>
  );
}

/** Not when the file itself is the problem. */
const isWorthRepeating = (error: Error) =>
  !(error instanceof ApiError) || ![403, 404, 413, 422].includes(error.status);
