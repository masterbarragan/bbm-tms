import { useState } from "react";
import { SelectField, TextField } from "../../components/Field";
import { Form } from "../../components/Form";
import { FormError } from "../../components/states";
import { countOf } from "../../lib/formats";
import { SendingHint } from "./SendingHint";
import {
  TAKES_MANY,
  TARGET_LABELS,
  VALUE_LABELS,
  type Listed,
  type Mapping,
  type Preview,
  type Target,
} from "./api";

/** The same with another value for one name, or without it. */
function withEntry<T extends string>(all: Record<string, T>, name: string, value: string) {
  const others = Object.entries(all).filter(([other]) => other !== name);
  return Object.fromEntries(value ? [...others, [name, value as T]] : others) as Record<string, T>;
}

const PREFIX_FORMAT = {
  pattern: String.raw`\s*[A-Za-z][A-Za-z0-9\-]*-[A-Za-z0-9\-]*\s*`,
  "data-format": "Start with a letter and end with a hyphen, such as SHOP-.",
};

export function MappingStep(props: {
  shown: Preview;
  mapping: Mapping;
  onChange: (mapping: Mapping) => void;
  isChecking: boolean;
  error: Error | null;
  onCheck: () => Promise<unknown>;
  onBack: () => void;
}) {
  const { shown, mapping, onChange, isChecking, error, onCheck, onBack } = props;
  const [isTitleMissing, setIsTitleMissing] = useState(false);
  const isQase = shown.layout === "qase";
  const targets = Object.values(mapping.columns);
  const setColumn = (name: string, target: string) =>
    onChange({ ...mapping, columns: withEntry<Target>(mapping.columns, name, target) });
  /** Whether a column before this one goes to the same place already. */
  const isTaken = (name: string) => {
    const target = mapping.columns[name];
    const first = shown.columns.find((column) => mapping.columns[column.name] === target)?.name;
    return target !== undefined && !TAKES_MANY.includes(target) && first !== name;
  };
  // The path of a suite has a tick of its own.
  const columns = shown.columns.filter(({ name }) => !(isQase && name === "suite"));
  const hasProblem = columns.some(({ name }) => isTaken(name));
  const hasTitle = targets.includes("title");
  // Those of another column are out of date. The next check brings new ones.
  const isCurrent = (field: Listed) =>
    shown.columns.every(
      ({ name }) => (mapping.columns[name] === field) === (shown.mapping.columns[name] === field),
    );
  const values = shown.unknown_values.filter(({ field }) => isCurrent(field));

  return (
    <Form
      className="wizard-step"
      onSubmit={() => {
        setIsTitleMissing(!hasTitle);
        if (hasTitle && !hasProblem) return onCheck();
      }}
    >
      <p>
        {isQase && "This is an export of Qase. "}
        {shown.layout === "tms" && "This is an export of the TMS. "}
        Check where each column goes. In test cases that exist already, a field without a column
        stays as it is, and an empty cell clears it.
      </p>
      <fieldset className="card mapping">
        <legend>Columns of the file</legend>
        {columns.map(({ name, samples }, index) => (
          <SelectField
            key={name}
            label={name}
            name={`column-${index}`}
            hint={samples.length > 0 ? `For example: ${samples.join(" | ")}` : "Empty"}
            value={mapping.columns[name] ?? ""}
            problem={
              isTaken(name) ? "Another column goes there already. Only one can." : undefined
            }
            onChange={(event) => setColumn(name, event.target.value)}
          >
            <option value="">Do not import</option>
            {Object.entries(TARGET_LABELS).map(([target, label]) => (
              <option key={target} value={target}>
                {label}
              </option>
            ))}
          </SelectField>
        ))}
      </fieldset>
      {isQase && shown.columns.some(({ name }) => name === "suite") && (
        <div className="checks">
          <label>
            <input
              type="checkbox"
              checked={mapping.columns.suite === "suite"}
              onChange={(event) => setColumn("suite", event.target.checked ? "suite" : "")}
            />
            Add the path of the suite as a tag, such as suite: ui/cart
          </label>
        </div>
      )}
      {targets.includes("key") && (
        <TextField
          label="In front of keys that are only a number (optional)"
          name="mapping.key_prefix"
          hint="With SHOP-, the number 12 becomes the key SHOP-12."
          value={mapping.key_prefix}
          error={error}
          autoComplete="off"
          {...PREFIX_FORMAT}
          onChange={(event) => onChange({ ...mapping, key_prefix: event.target.value })}
        />
      )}
      {values.length > 0 && (
        <fieldset className="card mapping">
          <legend>Values that the TMS does not know</legend>
          <p className="hint">Test cases with a value that has no meaning here are errors.</p>
          {values.map(({ field, value, cases }, index) => (
            <SelectField
              key={`${field} ${value}`}
              label={`${TARGET_LABELS[field]}: ${value}`}
              name={`value-${index}`}
              hint={countOf(cases, "case")}
              value={mapping.values[field][value] ?? ""}
              onChange={(event) => {
                const meanings = withEntry(mapping.values[field], value, event.target.value);
                onChange({ ...mapping, values: { ...mapping.values, [field]: meanings } });
              }}
            >
              <option value="">No meaning chosen</option>
              {Object.entries(VALUE_LABELS[field]).map(([own, label]) => (
                <option key={own} value={own}>
                  {label}
                </option>
              ))}
            </SelectField>
          ))}
        </fieldset>
      )}
      {!hasTitle && (isTitleMissing || shown.needs_title) && (
        <p className="form-error" role="alert">
          Choose the column with the title. A test case cannot do without one.
        </p>
      )}
      {!isChecking && <FormError error={error} fields={["mapping.key_prefix"]} />}
      <div role="status">
        {isChecking && (
          <div className="updating">
            <span className="spinner" aria-hidden="true" />
            <p>{shown.cases.length > 0 ? `Checking ${countOf(shown.cases.length, "case")}` : "Checking the file"}</p>
            <SendingHint />
          </div>
        )}
      </div>
      <div className="form-actions">
        <button type="submit" className="button primary" aria-disabled={isChecking}>
          {error && !isChecking ? "Try again" : "Preview"}
        </button>
        <button type="button" className="button" onClick={onBack} disabled={isChecking}>
          Back
        </button>
      </div>
    </Form>
  );
}
