import { useRef, useState } from "react";
import { SelectField } from "../../components/Field";
import { Form } from "../../components/Form";
import { Empty, errorMessage } from "../../components/states";
import { countOf } from "../../lib/formats";
import { SendingHint } from "./SendingHint";
import { SuiteTags } from "./SuiteTags";
import { CaseTable, OUTCOME_LABELS } from "./CaseTable";
import type { Outcome, Preview } from "./api";

export function PreviewStep(props: {
  shown: Preview;
  isChecking: boolean;
  isImporting: boolean;
  /** An import before this one got no answer, and trying this one again is not the same. */
  mayBeThere: boolean;
  /** An earlier attempt at this same import got no answer. Trying again is safe. */
  isRepeat: boolean;
  /** With an error: whether this attempt, or only one before it, may have worked. */
  mayHaveWorked: "now" | "before" | null;
  /** Where to look at the test cases. */
  casesPage: string;
  error: Error | null;
  onImport: (skipErrors: boolean) => Promise<unknown>;
  onBack: () => void;
}) {
  const { shown, isChecking, isImporting, mayBeThere, isRepeat, mayHaveWorked } = props;
  const { casesPage, error, onImport, onBack } = props;
  const { counts, cases, warnings, without_key: withoutKey } = shown;
  const [only, setOnly] = useState<Outcome | "">("");
  const [skipErrors, setSkipErrors] = useState(false);
  const [isTickMissing, setIsTickMissing] = useState(false);
  const tick = useRef<HTMLInputElement>(null);
  const [hasLooked, setHasLooked] = useState(false);
  const [isLookMissing, setIsLookMissing] = useState(false);
  const lookTick = useRef<HTMLInputElement>(null);
  const isBusy = isChecking || isImporting;
  const others = cases.length - counts.error;
  const back = (
    <button type="button" className="button" onClick={onBack} disabled={isBusy}>
      Back
    </button>
  );
  const leftOut = <LeftOut shown={shown} />;
  if (cases.length === 0) {
    return (
      <div className="wizard-step">
        <Empty title="The file has no cases">
          <p>Below the header, it needs at least one row with a title.</p>
        </Empty>
        {leftOut}
        <div className="form-actions">{back}</div>
      </div>
    );
  }
  return (
    <Form
      className="wizard-step wide"
      onSubmit={() => {
        if (mayBeThere && !hasLooked) {
          setIsLookMissing(true);
          lookTick.current?.focus();
          return;
        }
        if (counts.error > 0 && !skipErrors) {
          setIsTickMissing(true);
          tick.current?.focus();
          return;
        }
        return onImport(skipErrors);
      }}
    >
      <p className="counts">
        {counts.new.toLocaleString("en")} new, {counts.changed.toLocaleString("en")} changed,{" "}
        {counts.unchanged.toLocaleString("en")} unchanged, {counts.error.toLocaleString("en")} with
        errors
      </p>
      {counts.new + counts.changed > 0 && (
        <p>Test cases that are not in the file stay as they are. An import cannot be undone.</p>
      )}
      {warnings.length + withoutKey > 0 && (
        <ul className="notice warnings">
          {warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
          {withoutKey > 0 && (
            <li>
              {countOf(withoutKey, "new case")} {withoutKey === 1 ? "has" : "have"} no key.{" "}
              {isRepeat
                ? `Trying this import again does not create ${withoutKey === 1 ? "it" : "them"} twice.`
                : `Importing this file again would create ${withoutKey === 1 ? "it" : "them"} again.`}
            </li>
          )}
        </ul>
      )}
      {leftOut}
      <SuiteTags suites={shown.suite_tags} />
      <SelectField
        label="Show"
        name="only"
        value={only}
        onChange={(event) => setOnly(event.target.value as Outcome | "")}
      >
        <option value="">All ({cases.length.toLocaleString("en")})</option>
        {Object.entries(OUTCOME_LABELS).map(([outcome, label]) => (
          <option key={outcome} value={outcome}>
            {label} ({counts[outcome as Outcome].toLocaleString("en")})
          </option>
        ))}
      </SelectField>
      <CaseTable key={only} cases={only ? cases.filter(({ outcome }) => outcome === only) : cases} />
      {counts.new + counts.changed === 0 ? (
        <p>
          {others === 0
            ? "Every test case in the file has an error, so there is nothing to import."
            : "There is nothing to import: the test cases here are already the same."}
        </p>
      ) : (
        counts.error > 0 && (
          <div className="checks">
            <label>
              <input
                ref={tick}
                type="checkbox"
                checked={skipErrors}
                aria-invalid={isTickMissing && !skipErrors ? true : undefined}
                aria-describedby={isTickMissing && !skipErrors ? "tick-missing" : undefined}
                onChange={(event) => setSkipErrors(event.target.checked)}
              />
              Import the other {others === 1 ? "case" : countOf(others, "case")}
            </label>
            {isTickMissing && !skipErrors && (
              <p className="field-error" id="tick-missing" role="alert">
                {countOf(counts.error, "case")} with errors will not be imported. Tick this to
                import without {counts.error === 1 ? "it" : "them"}, or correct the file.
              </p>
            )}
          </div>
        )
      )}
      {mayBeThere && counts.new + counts.changed > 0 && (
        <div className="checks">
          <p>
            {/* Without `opener` the new tab does not know who is signed in here. */}
            <a href={casesPage} target="_blank" rel="opener">
              Look at the test cases
            </a>{" "}
            (opens a new tab).{" "}
            {isRepeat
              ? "An import before this one got no answer either. If it worked, this one adds cases without a key a second time."
              : "If the last import worked, importing again would add cases without a key a second time."}
          </p>
          <label>
            <input
              ref={lookTick}
              type="checkbox"
              checked={hasLooked}
              aria-invalid={isLookMissing && !hasLooked ? true : undefined}
              aria-describedby={isLookMissing && !hasLooked ? "look-missing" : undefined}
              onChange={(event) => setHasLooked(event.target.checked)}
            />
            I looked at the test cases and want to import this
          </label>
          {isLookMissing && !hasLooked && (
            <p className="field-error" id="look-missing" role="alert">
              Look at the test cases first, then tick this.
            </p>
          )}
        </div>
      )}
      {!isBusy && error && (
        <div className="import-error" role="alert">
          <p className="form-error">{errorMessage(error)}</p>
          {mayHaveWorked && (
            <p>
              {mayHaveWorked === "now"
                ? "The import may have worked all the same."
                : "An earlier attempt got no answer and may have worked."}{" "}
              “Try again” is safe: it does not import twice.
            </p>
          )}
        </div>
      )}
      <div role="status">
        {isBusy && (
          <div className="updating">
            <span className="spinner" aria-hidden="true" />
            <p>{isImporting ? "Importing" : `Checking ${countOf(cases.length, "case")}`}</p>
            <SendingHint />
          </div>
        )}
      </div>
      <div className="form-actions">
        {counts.new + counts.changed > 0 && (
          <button type="submit" className="button primary" aria-disabled={isBusy}>
            {isImporting ? "Importing" : error && !isBusy ? "Try again" : "Import"}
          </button>
        )}
        {back}
      </div>
    </Form>
  );
}

/** What is in the file and will not be in the TMS. */
function LeftOut({ shown }: { shown: Preview }) {
  const { unused_columns, suite_rows, skipped_rows } = shown;
  if (unused_columns.length + suite_rows + skipped_rows === 0) return null;
  return (
    <section className="card left-out" aria-label="Not imported">
      <h3>Not imported</h3>
      <ul>
        {unused_columns.map(({ name, cases }) => (
          <li key={name}>
            The column {name}, which {countOf(cases, "case")} {cases === 1 ? "uses" : "use"}
          </li>
        ))}
        {suite_rows > 0 && (
          <li>
            {suite_rows === 1
              ? "1 row that is a suite and not a case"
              : `${suite_rows.toLocaleString("en")} rows that are suites and not cases`}
          </li>
        )}
        {skipped_rows > 0 && (
          <li>{countOf(skipped_rows, "row")} without a key, a title and steps</li>
        )}
      </ul>
    </section>
  );
}
