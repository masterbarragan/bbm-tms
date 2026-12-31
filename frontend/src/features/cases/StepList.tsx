import { Link } from "react-router";
import { useProject } from "../../lib/projects";
import { capital, isShared, stepNumbers, withNumbers, type CaseStep, type Step } from "./api";

/** Steps to read. Those of a shared step are a group with its name. */
export function StepList({ steps }: { steps: CaseStep[] }) {
  const project = useProject();
  return (
    <ol className="steps">
      {withNumbers(steps).map(({ entry, first, last }) =>
        isShared(entry) ? (
          <li key={first} className="card shared-group">
            <h3>
              {capital(stepNumbers({ first, last }))}:{" "}
              <Link to={`/p/${project.slug}/shared-steps/${entry.shared_step_id}`}>{entry.name}</Link>
            </h3>
            <SharedStepList steps={entry.steps} first={first} Heading="h4" />
          </li>
        ) : (
          <li key={first} className="card step">
            <h3>Step {first}</h3>
            <StepText step={entry} />
          </li>
        ),
      )}
    </ol>
  );
}

/** The steps of one shared step, inside its group. The heading level fits the page around it. */
export function SharedStepList(props: { steps: Step[]; first: number; Heading: "h3" | "h4" }) {
  const { steps, first, Heading } = props;
  return (
    <ol className="steps">
      {steps.map((step, index) => (
        <li key={index} className="step">
          <Heading>Step {first + index}</Heading>
          <StepText step={step} />
        </li>
      ))}
    </ol>
  );
}

function StepText({ step }: { step: Step }) {
  return (
    <dl>
      <Part name="Action" text={step.action} />
      <Part name="Test data" text={step.data} />
      <Part name="Expected result" text={step.expected} />
    </dl>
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
