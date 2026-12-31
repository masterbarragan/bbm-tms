import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { flushSync } from "react-dom";
import { TextAreaField } from "../../components/Field";
import { ApiError } from "../../lib/api";
import { useProject } from "../../lib/projects";
import { useOneClick } from "../../lib/useOneClick";
import { InsertDialog } from "../shared-steps/InsertDialog";
import { SharedStepList } from "./StepList";
import {
  capital,
  isShared,
  stepNumbers,
  withNumbers,
  type CaseStep,
  type SharedSteps,
  type Step,
} from "./api";

/** Stays with the entry when it moves, so its text, message and focus do too. */
interface WithId {
  id: number;
}
type DraftStep = Step & WithId;
type DraftShared = SharedSteps & WithId;
export type DraftEntry = DraftStep | DraftShared;

const TEXT_LIMIT = 2000;

// Higher than any id in a draft from before a reload.
let lastId = Date.now();
export const newStep = (step: Step = { action: "", data: "", expected: "" }): DraftStep => ({
  ...step,
  id: ++lastId,
});
export const newEntry = (entry: CaseStep): DraftEntry => ({ ...entry, id: ++lastId });

export const isEmptyStep = (entry: CaseStep) =>
  !isShared(entry) && !(entry.action + entry.data + entry.expected).trim();

/** As the server takes them. The text of a shared step always comes from the library. */
export const stepsToSave = (entries: DraftEntry[]) =>
  entries
    .filter((entry) => !isEmptyStep(entry))
    .map((entry) =>
      isShared(entry)
        ? { shared_step_id: entry.shared_step_id }
        : { action: entry.action, data: entry.data, expected: entry.expected },
    );

/** Names of the fields of one step in the form. */
const stepField = (id: number, part: keyof Step | "shared_step_id") => `steps.${id}.${part}`;

/** All fields that can show a message of their own. */
export const stepFields = (entries: DraftEntry[]) =>
  entries.flatMap((entry) =>
    isShared(entry)
      ? [stepField(entry.id, "shared_step_id")]
      : (["action", "data", "expected"] as const).map((part) => stepField(entry.id, part)),
  );

/** The server counts the entries it got. Here each one goes by its own id. */
export function namedByStep(error: unknown, entries: DraftEntry[]) {
  if (!(error instanceof ApiError)) return error;
  const sent = entries.filter((entry) => !isEmptyStep(entry));
  const details = error.details.map((detail) => {
    const [list, index, part] = detail.field.split(".");
    const entry = list === "steps" ? sent[Number(index)] : undefined;
    return entry && part ? { ...detail, field: `steps.${entry.id}.${part}` } : detail;
  });
  return new ApiError(error.status, error.code, error.message, details);
}

const buttonId = (id: number, action: string) => `step-${id}-${action}`;

/** Where the user can go on: the first field of a step, or a shared step as a whole. */
const placeOf = (entry: DraftEntry) =>
  stepField(entry.id, isShared(entry) ? "shared_step_id" : "action");

interface Props {
  steps: DraftEntry[];
  onChange: (steps: DraftEntry[]) => void;
  /** While it saves, nothing can be typed that would then be lost. */
  locked: boolean;
  error: unknown;
  /** What the steps are of: a test case can have shared steps, and a shared step needs a step. */
  owner: "test case" | "shared step";
  most: number;
}

export function StepsEditor({ steps, onChange, locked, error, owner, most }: Props) {
  const [status, setStatus] = useState("");
  /** While the dialog is open: the entry that a shared step goes below, or null for the end. */
  const [insertBelow, setInsertBelow] = useState<number | null>();
  // An answer of the server comes later than the click, and may find other steps.
  const latest = useRef(steps);
  useLayoutEffect(() => {
    latest.current = steps;
  }, [steps]);
  const { changeOnce, focusNext } = useOneClick();
  const mayShare = owner === "test case";
  const numbered = withNumbers(steps);
  const total = numbered.at(-1)?.last ?? 0;
  const isFull = total >= most;
  const needsOne = !mayShare && steps.every(isEmptyStep);

  /** Shows the new order, then puts the focus where the user can go on. */
  function change(next: DraftEntry[], message: string, focus: string[]) {
    if (locked) return;
    flushSync(() => {
      onChange(next);
      setStatus(message);
      setInsertBelow(undefined);
    });
    focusNext(focus);
  }

  const numbersAt = (entries: DraftEntry[], index: number) =>
    stepNumbers(withNumbers(entries)[index] ?? { first: 1, last: 1 });

  function add(index: number) {
    const step = newStep();
    const next = steps.toSpliced(index, 0, step);
    change(next, `${capital(numbersAt(next, index))} was added.`, [placeOf(step)]);
  }

  function insert(shared: SharedSteps) {
    const entry = newEntry(shared);
    const now = latest.current;
    const index = now.findIndex((step) => step.id === insertBelow) + 1 || now.length;
    const next = now.toSpliced(index, 0, entry);
    change(next, `${shared.name} was added as ${numbersAt(next, index)}.`, [placeOf(entry)]);
  }

  function move(index: number, by: 1 | -1) {
    const entry = steps[index];
    if (!entry) return;
    const next = steps.toSpliced(index, 1).toSpliced(index + by, 0, entry);
    const [same, other] = by === 1 ? ["down", "up"] : ["up", "down"];
    const isOne = !isShared(entry) || entry.steps.length === 1;
    change(
      next,
      `${capital(numbersAt(steps, index))} ${isOne ? "is" : "are"} now ${numbersAt(next, index + by)}.`,
      [buttonId(entry.id, same as string), buttonId(entry.id, other as string)],
    );
  }

  function remove(index: number) {
    const entry = steps[index];
    const next = steps.toSpliced(index, 1);
    const neighbour = next[index] ?? next[index - 1];
    const what =
      entry && isShared(entry) ? entry.name : capital(numbersAt(steps, index));
    change(next, `${what} was removed.`, [neighbour ? placeOf(neighbour) : "add-step"]);
  }

  function unshare(index: number, shared: DraftShared) {
    const copies = shared.steps.map((step) => newStep(step));
    change(
      steps.toSpliced(index, 1, ...copies),
      `${shared.name} was turned into normal steps, which you can edit here.`,
      copies.slice(0, 1).map(placeOf),
    );
  }

  const update = (id: number, part: keyof Step, value: string) =>
    onChange(steps.map((step) => (step.id === id ? { ...step, [part]: value } : step)));

  return (
    <section className="case-section" aria-labelledby="steps">
      <h2 id="steps">Steps</h2>
      <p className="hint">
        {isFull
          ? `This ${owner} has ${total} steps, and more are not possible.`
          : "A step that you leave completely empty is not saved."}
      </p>
      <ol className="steps">
        {numbered.map(({ entry, first, last }, index) => {
          const numbers = stepNumbers({ first, last });
          const buttons = (
            <div className="step-actions">
              <button
                type="button"
                className="button"
                id={buttonId(entry.id, "up")}
                aria-disabled={index === 0}
                onClick={(event) => changeOnce(event, () => move(index, -1))}
              >
                Move up <span className="visually-hidden">{numbers}</span>
              </button>
              <button
                type="button"
                className="button"
                id={buttonId(entry.id, "down")}
                aria-disabled={index === steps.length - 1}
                onClick={(event) => changeOnce(event, () => move(index, 1))}
              >
                Move down <span className="visually-hidden">{numbers}</span>
              </button>
              <button
                type="button"
                className="button"
                aria-disabled={isFull}
                onClick={(event) => changeOnce(event, () => add(index + 1))}
              >
                Insert below <span className="visually-hidden">{numbers}</span>
              </button>
              {mayShare && (
                <button
                  type="button"
                  className="button"
                  aria-disabled={isFull}
                  onClick={(event) => changeOnce(event, () => setInsertBelow(entry.id))}
                >
                  Insert shared step below <span className="visually-hidden">{numbers}</span>
                </button>
              )}
              {isShared(entry) && (
                <button
                  type="button"
                  className="button"
                  onClick={(event) => changeOnce(event, () => unshare(index, entry))}
                >
                  Turn into normal steps <span className="visually-hidden">{numbers}</span>
                </button>
              )}
              <button
                type="button"
                className="button"
                aria-disabled={!mayShare && steps.length === 1}
                onClick={(event) => changeOnce(event, () => remove(index))}
              >
                Remove <span className="visually-hidden">{numbers}</span>
              </button>
            </div>
          );
          if (isShared(entry)) {
            return (
              <li key={entry.id}>
                <SharedGroup entry={entry} first={first} numbers={numbers} error={error}>
                  {buttons}
                </SharedGroup>
              </li>
            );
          }
          const field = (part: keyof Step) => ({
            name: stepField(entry.id, part),
            value: entry[part],
            onChange: (event: { target: { value: string } }) =>
              update(entry.id, part, event.target.value),
            readOnly: locked,
            "data-limit": TEXT_LIMIT,
            error,
          });
          return (
            <li key={entry.id}>
              <fieldset className="card step">
                <legend>Step {first}</legend>
                <TextAreaField
                  label="Action"
                  required={!isEmptyStep(entry) || (needsOne && index === 0)}
                  {...field("action")}
                />
                <TextAreaField label="Test data (optional)" {...field("data")} />
                <TextAreaField label="Expected result (optional)" {...field("expected")} />
                {buttons}
              </fieldset>
            </li>
          );
        })}
      </ol>
      <div className="step-actions">
        <button
          type="button"
          className="button"
          id="add-step"
          aria-disabled={isFull}
          onClick={(event) => changeOnce(event, () => add(steps.length))}
        >
          Add step
        </button>
        {mayShare && (
          <button
            type="button"
            className="button"
            id="add-shared-step"
            aria-disabled={isFull}
            onClick={(event) => changeOnce(event, () => setInsertBelow(null))}
          >
            Insert shared step <span className="visually-hidden">at the end</span>
          </button>
        )}
      </div>
      <p className="visually-hidden" role="status">
        {status}
      </p>
      {insertBelow !== undefined && (
        <InsertDialog
          room={most - total}
          onInsert={insert}
          onClose={() => setInsertBelow(undefined)}
          changeOnce={changeOnce}
        />
      )}
    </section>
  );
}

interface GroupProps {
  entry: DraftShared;
  first: number;
  numbers: string;
  error: unknown;
  children: ReactNode;
}

/** A shared step in a case that is being edited. Its text can only be read here. */
function SharedGroup({ entry, first, numbers, error, children }: GroupProps) {
  const project = useProject();
  const name = stepField(entry.id, "shared_step_id");
  const problem =
    error instanceof ApiError ? error.details.find((detail) => detail.field === name) : undefined;
  return (
    // It takes the focus itself: nothing in it can be typed in.
    <fieldset
      className="card shared-group"
      name={name}
      tabIndex={-1}
      aria-describedby={problem && `${name}-error`}
    >
      <legend>
        {capital(numbers)}: {entry.name}
      </legend>
      {problem && (
        <p className="field-error" id={`${name}-error`} role="alert">
          {problem.message}
        </p>
      )}
      <p className="hint">
        A shared step. Its text cannot be changed here.{" "}
        <a
          href={`/p/${project.slug}/shared-steps/${entry.shared_step_id}`}
          target="_blank"
          // Without this the new tab does not know who is signed in here.
          rel="opener"
        >
          Open {entry.name} <span className="visually-hidden">in a new tab</span>
        </a>
      </p>
      <SharedStepList steps={entry.steps} first={first} Heading="h3" />
      {children}
    </fieldset>
  );
}
