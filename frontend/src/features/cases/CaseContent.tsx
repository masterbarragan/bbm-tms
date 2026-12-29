import { Link } from "react-router";
import { NotFound } from "../../components/NotFound";
import { LoadError } from "../../components/states";
import { ApiError } from "../../lib/api";
import { useProject } from "../../lib/projects";
import type { Step } from "./api";

/** What a case says, for its page and for an old version. */
export function CaseContent({ preconditions, steps }: { preconditions: string; steps: Step[] }) {
  return (
    <>
      <section className="case-section" aria-labelledby="preconditions">
        <h2 id="preconditions">Preconditions</h2>
        {preconditions.trim() ? (
          <p className="plain-text">{preconditions}</p>
        ) : (
          <p className="muted">No preconditions</p>
        )}
      </section>
      <section className="case-section" aria-labelledby="steps">
        <h2 id="steps">Steps</h2>
        {steps.length === 0 && <p className="muted">No steps yet</p>}
        {steps.length > 0 && (
          <ol className="steps">
            {steps.map((step, index) => (
              <li key={index} className="card step">
                <h3>Step {index + 1}</h3>
                <dl>
                  <Part name="Action" text={step.action} />
                  <Part name="Test data" text={step.data} />
                  <Part name="Expected result" text={step.expected} />
                </dl>
              </li>
            ))}
          </ol>
        )}
      </section>
    </>
  );
}

function Part({ name, text }: { name: string; text: string }) {
  if (!text.trim()) return null;
  return (
    <div>
      <dt>{name}</dt>
      <dd className="plain-text">{text}</dd>
    </div>
  );
}

const isMissing = (error: unknown) => error instanceof ApiError && error.status === 404;

/** For the pages of one case: it does not exist, or it could not be loaded. */
export function CaseLoadError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const project = useProject();
  if (!isMissing(error)) return <LoadError error={error} onRetry={onRetry} />;
  return (
    <NotFound title="Test case not found">
      <p>It may have been deleted, or it belongs to another project.</p>
      <Link className="button" to={`/p/${project.slug}/cases`}>
        All test cases
      </Link>
    </NotFound>
  );
}
