import { Link } from "react-router";
import { countOf } from "../../lib/formats";
import { useProject } from "../../lib/projects";
import { CaseTable } from "./CaseTable";
import type { ImportResult } from "./api";

export function ResultStep({ result, onAgain }: { result: ImportResult; onAgain: () => void }) {
  const project = useProject();
  return (
    <div className="wizard-step wide">
      <p className="counts">
        {countOf(result.created, "case")} created, {result.updated.toLocaleString("en")} changed,{" "}
        {result.unchanged.toLocaleString("en")} unchanged, {result.errors.toLocaleString("en")}{" "}
        skipped
      </p>
      {result.skipped.length > 0 && (
        <section aria-label="Skipped because of errors">
          <h3>Skipped because of errors</h3>
          <CaseTable cases={result.skipped} />
        </section>
      )}
      <div className="form-actions">
        <Link className="button primary" to={`/p/${project.slug}/cases`}>
          All test cases
        </Link>
        <button type="button" className="button" onClick={onAgain}>
          Import another file
        </button>
      </div>
    </div>
  );
}
