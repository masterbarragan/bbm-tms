import { useState } from "react";
import { keepFocusInPage } from "../../lib/focus";
import type { CasePlan, Outcome, RowError } from "./api";

export const OUTCOME_LABELS: Record<Outcome, string> = {
  new: "New",
  changed: "Changed",
  unchanged: "Unchanged",
  error: "Error",
};

/** A browser gets slow with thousands of rows. */
const AT_ONCE = 100;

type Shown = Pick<CasePlan, "row" | "key" | "title" | "errors"> & Partial<CasePlan>;

export function CaseTable({ cases }: { cases: Shown[] }) {
  const [most, setMost] = useState(AT_ONCE);
  const rows = cases.slice(0, most);
  const hasSteps = cases.some(({ steps }) => steps !== undefined);
  return (
    <div>
      {rows.length > 0 && (
        <div className="table-wrap">
          {/* The roles, because some screen readers see no table in one that CSS lays out as blocks. */}
          <table className="case-table stacked" role="table">
            <thead role="rowgroup">
              <tr role="row">
                {["Row", "Key", "Title", ...(hasSteps ? ["Steps"] : []), "Outcome"].map((name) => (
                  <th key={name} scope="col" role="columnheader">
                    {name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody role="rowgroup">
              {rows.map((item) => (
                <tr role="row" key={item.row}>
                  <td role="cell" data-label="Row">
                    {item.row}
                  </td>
                  <td role="cell" data-label="Key" className="tag-name">
                    {item.key ? <code>{item.key}</code> : <span className="muted">Automatic</span>}
                  </td>
                  <td role="cell" data-label="Title" className="case-title">
                    {item.title || <span className="muted">None</span>}
                  </td>
                  {hasSteps && (
                    <td role="cell" data-label="Steps">
                      {item.steps}
                    </td>
                  )}
                  <td role="cell" data-label="Outcome" className="import-outcome">
                    <strong>{OUTCOME_LABELS[item.outcome ?? "error"]}</strong>
                    {item.changes && item.changes.length > 0 && (
                      <>: {item.changes.join(", ")}</>
                    )}
                    {item.notes?.map((note) => <p key={note}>{note}</p>)}
                    <Errors errors={item.errors} row={item.row} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="load-more">
        <p role="status">
          Showing {rows.length.toLocaleString("en")} of {cases.length.toLocaleString("en")}
        </p>
        {cases.length > most && (
          <button
            type="button"
            className="button"
            onClick={() => {
              setMost(most + AT_ONCE);
              // The button is gone after the last rows.
              keepFocusInPage();
            }}
          >
            Show more
          </button>
        )}
      </div>
    </div>
  );
}

function Errors({ errors, row }: { errors: RowError[]; row: number }) {
  if (errors.length === 0) return null;
  return (
    <ul className="row-errors">
      {errors.map((error, index) => (
        <li key={index}>
          {error.row !== row && `Row ${error.row}: `}
          {error.message}
        </li>
      ))}
    </ul>
  );
}
