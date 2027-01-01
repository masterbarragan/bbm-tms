import { SelectField } from "../../components/Field";

export type Separator = "comma" | "semicolon";

/**
 * Spreadsheet programs take the sign from the region of the computer, which a page cannot see.
 * Where numbers have a decimal comma, such as 1,5, it is nearly always the semicolon.
 */
export function usualSeparator(): Separator {
  const parts = new Intl.NumberFormat(navigator.language).formatToParts(1.5);
  return parts.some(({ type, value }) => type === "decimal" && value === ",") ? "semicolon" : "comma";
}

export function SeparatorField(props: {
  value: Separator;
  onChange: (value: Separator) => void;
  /** What it is for on this page. */
  purpose: string;
}) {
  return (
    <SelectField
      label="Your spreadsheet program separates columns with"
      name="separator"
      hint={`${props.purpose} If a file opens with everything in one column, choose the other one.`}
      value={props.value}
      onChange={(event) => props.onChange(event.target.value as Separator)}
    >
      <option value="comma">Commas, as in the US or Mexico</option>
      <option value="semicolon">Semicolons, as in Colombia, Spain or Germany</option>
    </SelectField>
  );
}
