import { useQuery } from "@tanstack/react-query";
import { memo, useMemo } from "react";
import { LoadError, Loading } from "../../components/states";
import { countOf } from "../../lib/formats";
import { useProject } from "../../lib/projects";
import { versionQuery, type Version } from "../cases/api";
import { CaseContent } from "../cases/CaseContent";
import { diffVersions, type ComparedStep, type NumberedStep, type Piece, type StepChange } from "./diff";

type Content = Pick<Version, "version" | "title" | "preconditions" | "steps">;
/** The text itself, or the number of the version to load it from. */
export type Source = number | Content;

function useContent(caseKey: string, createdAt: string, source: Source | null) {
  const project = useProject();
  const isNumber = typeof source === "number";
  const loaded = useQuery({
    ...versionQuery(project, caseKey, String(source), createdAt),
    enabled: isNumber,
  });
  return { ...loaded, data: isNumber ? loaded.data : (source ?? undefined) };
}

/** What is different in version `to` of a case, or the whole version without a `from`. */
export const Changes = memo(function Changes(props: {
  caseKey: string;
  /** Of the case or its first version. Another case may get the same key. */
  createdAt: string;
  from: Source | null;
  to: Source;
}) {
  const { caseKey, createdAt, from, to } = props;
  const after = useContent(caseKey, createdAt, to);
  const before = useContent(caseKey, createdAt, from);
  if (after.data && (from === null || before.data)) {
    return before.data ? (
      <Compared before={before.data} after={after.data} />
    ) : (
      <WholeVersion version={after.data} />
    );
  }
  const failed = [before, after].filter((query) => query.isError);
  if (failed.length === 0) return <Loading label="Comparing versions" />;
  return (
    <LoadError
      error={failed[0]?.error}
      onRetry={() => failed.forEach((query) => void query.refetch())}
    />
  );
});

function WholeVersion({ version }: { version: Content }) {
  return (
    <>
      <section className="case-section" aria-labelledby="title">
        <h2 id="title">Title</h2>
        <p className="plain-text">{version.title}</p>
      </section>
      <CaseContent preconditions={version.preconditions} steps={version.steps} />
    </>
  );
}

function Compared({ before, after }: { before: Content; after: Content }) {
  const { title, preconditions, steps, isShort } = useMemo(
    () => diffVersions(before, after),
    [before, after],
  );
  const summary = [
    before.title !== after.title && "the title changed",
    before.preconditions !== after.preconditions && "the preconditions changed",
    ...(["changed", "added", "removed"] as const).map((mark) => {
      const count = steps.filter((step) => step.mark === mark).length;
      return count > 0 && `${countOf(count, "step")} ${mark}`;
    }),
  ].filter(Boolean);
  if (summary.length === 0) return <p className="same-versions">These versions are the same</p>;
  return (
    <>
      <p>
        From version {before.version} to version {after.version}: {summary.join(", ")}.
      </p>
      <p className="hint">
        <ins>
          <span className="mark">+</span>Added words
        </ins>{" "}
        have a plus and a line below,{" "}
        <del>
          <span className="mark">−</span>removed words
        </del>{" "}
        have a minus and are crossed out.
        {isShort &&
          " Some texts are too long or too different to compare word by word. They are shown whole, first the old one and then the new one."}
      </p>
      <section className="case-section" aria-labelledby="title">
        <h2 id="title">Title</h2>
        <Difference pieces={title} />
      </section>
      <section className="case-section" aria-labelledby="preconditions">
        <h2 id="preconditions">Preconditions</h2>
        {before.preconditions !== after.preconditions || after.preconditions.trim() ? (
          <Difference pieces={preconditions} />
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
              <StepCard key={index} step={step} />
            ))}
          </ol>
        )}
      </section>
    </>
  );
}

const STEP_MARKS = { changed: "~ Changed", added: "+ Added", removed: "− Removed" };

function StepCard({ step }: { step: ComparedStep }) {
  const { mark, before, after } = step;
  const shown = (after ?? before) as NumberedStep;
  const moved = before && after && before.number !== after.number;
  return (
    <li className={`card step ${mark}-step`}>
      <h3>
        Step {shown.number}
        {moved && <span className="muted"> (was step {before.number})</span>}
        {mark === "removed" && <span className="muted"> before</span>}
        {mark !== "same" && (
          <>
            {" "}
            <strong className="step-mark">{STEP_MARKS[mark]}</strong>
          </>
        )}
      </h3>
      <SharedLine step={step} />
      <dl>
        <Part name="Action" step={step} field="action" />
        <Part name="Test data" step={step} field="data" />
        <Part name="Expected result" step={step} field="expected" />
      </dl>
    </li>
  );
}

/** Whether the step comes from the library, and whether that changed. */
function SharedLine({ step: { mark, before, after } }: { step: StepChange }) {
  const was = before?.shared;
  const is = after?.shared;
  if (mark !== "changed" || was?.id === is?.id) {
    const shared = is ?? was;
    return shared && <p className="hint shared-line">From the shared step {shared.name}</p>;
  }
  return (
    <p className="shared-line">
      {was && `− No longer from the shared step ${was.name}. `}
      {is && `+ Now from the shared step ${is.name}.`}
    </p>
  );
}

function Part(props: { name: string; step: ComparedStep; field: "action" | "data" | "expected" }) {
  const { name, step, field } = props;
  const before = step.before?.[field] ?? "";
  const after = step.after?.[field] ?? "";
  const isChanged = step.pieces && before !== after;
  if (!isChanged && !before.trim() && !after.trim()) return null;
  return (
    <div>
      <dt>{name}</dt>
      {step.pieces ? (
        <Difference as="dd" pieces={step.pieces[field]} />
      ) : (
        // The whole step is marked, so its words need no marks of their own.
        <dd className="plain-text">{after || before}</dd>
      )}
    </div>
  );
}

function Difference({ pieces, as: Tag = "p" }: { pieces: Piece[]; as?: "p" | "dd" }) {
  return (
    <Tag className="plain-text">
      {pieces.map(({ mark, text }, index) => {
        if (mark === "same") return text;
        const Mark = mark === "added" ? "ins" : "del";
        return (
          <Mark key={index}>
            <span className="mark" aria-hidden="true">
              {mark === "added" ? "+" : "−"}
            </span>
            <span className="visually-hidden">{mark === "added" ? " added: " : " removed: "}</span>
            {text.trim() ? text.replaceAll("\n", "↵\n") : <Blank text={text} />}
            <span className="visually-hidden">, end. </span>
          </Mark>
        );
      })}
    </Tag>
  );
}

/** Spaces and line breaks alone would be a mark with nothing in it. */
function Blank({ text }: { text: string }) {
  return (
    <>
      <span aria-hidden="true">{text.replace(/[^\S\n]/g, "␣").replaceAll("\n", "↵\n")}</span>
      <span className="visually-hidden">only spaces or line breaks</span>
    </>
  );
}
