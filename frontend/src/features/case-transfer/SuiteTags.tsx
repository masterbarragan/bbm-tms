import { countOf } from "../../lib/formats";
import type { SuiteTag } from "./api";

/** Each suite that gets another tag than its path, with the whole path. */
export function SuiteTags({ suites }: { suites: SuiteTag[] }) {
  if (suites.length === 0) return null;
  return (
    <details className="card suite-tags" open={suites.length <= 10}>
      <summary>
        {countOf(suites.length, "suite")} {suites.length === 1 ? "gets" : "get"} a changed tag
      </summary>
      <p className="hint">
        A tag has at most 50 characters, no commas and only small letters. The sign at the end keeps
        suites apart that would look the same. It stays the same in later imports.
      </p>
      <div className="table-wrap">
        <table className="suite-table stacked" role="table">
          <thead role="rowgroup">
            <tr role="row">
              {["Suite", "Tag", "Cases"].map((name) => (
                <th key={name} scope="col" role="columnheader">
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody role="rowgroup">
            {suites.map(({ path, tag, cases }) => (
              <tr role="row" key={path}>
                <td role="cell" data-label="Suite">
                  {path}
                </td>
                <td role="cell" data-label="Tag">
                  {tag}
                </td>
                <td role="cell" data-label="Cases">
                  {cases}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
