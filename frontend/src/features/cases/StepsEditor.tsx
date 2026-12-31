import { useState } from "react";
import { flushSync } from "react-dom";
import { TextAreaField } from "../../components/Field";
import { useOneClick } from "../../lib/useOneClick";
import type { Step } from "./api";

export interface DraftStep extends Step {
  /** Stays with the step when it moves, so its text, message and focus do too. */
  id: number;
}

export const MAX_STEPS = 100;
const TEXT_LIMIT = 2000;

// Higher than any id in a draft from before a reload.
let lastId = Date.now();
export const newStep = (step: Step = { action: "", data: "", expected: "" }): DraftStep => ({
  ...step,
  id: ++lastId,
});

export const isEmptyStep = ({ action, data, expected }: Step) => !(action + data + expected).trim();

/** Names of the fields of one step in the form. */
export const stepField = (id: number, part: keyof Step) => `steps.${id}.${part}`;

const buttonId = (id: number, action: string) => `step-${id}-${action}`;

interface Props {
  steps: DraftStep[];
  onChange: (steps: DraftStep[]) => void;
  /** While it saves, nothing can be typed that would then be lost. */
  locked: boolean;
  error: unknown;
}

export function StepsEditor({ steps, onChange, locked, error }: Props) {
  const [status, setStatus] = useState("");
  const isFull = steps.length >= MAX_STEPS;
  const { changeOnce, focusNext } = useOneClick();

  /** Shows the new order, then puts the focus where the user can go on. */
  function change(next: DraftStep[], message: string, focus: string[]) {
    if (locked) return;
    flushSync(() => {
      onChange(next);
      setStatus(message);
    });
    focusNext(focus);
  }

  function add(index: number) {
    const step = newStep();
    change(steps.toSpliced(index, 0, step), `Step ${index + 1} was added.`, [
      stepField(step.id, "action"),
    ]);
  }

  function move(index: number, by: 1 | -1) {
    const step = steps[index];
    if (!step) return;
    const next = steps.toSpliced(index, 1).toSpliced(index + by, 0, step);
    const [same, other] = by === 1 ? ["down", "up"] : ["up", "down"];
    change(next, `Step ${index + 1} is now step ${index + by + 1}.`, [
      buttonId(step.id, same as string),
      buttonId(step.id, other as string),
    ]);
  }

  function remove(index: number) {
    const next = steps.toSpliced(index, 1);
    const neighbour = next[index] ?? next[index - 1];
    change(next, `Step ${index + 1} was removed.`, [
      neighbour ? stepField(neighbour.id, "action") : "add-step",
    ]);
  }

  const update = (id: number, part: keyof Step, value: string) =>
    onChange(steps.map((step) => (step.id === id ? { ...step, [part]: value } : step)));

  return (
    <section className="case-section" aria-labelledby="steps">
      <h2 id="steps">Steps</h2>
      <p className="hint">
        {isFull
          ? `This test case has ${MAX_STEPS} steps, and more are not possible.`
          : "A step that you leave completely empty is not saved."}
      </p>
      <ol className="steps">
        {steps.map((step, index) => {
          const number = index + 1;
          const field = (part: keyof Step) => ({
            name: stepField(step.id, part),
            value: step[part],
            onChange: (event: { target: { value: string } }) =>
              update(step.id, part, event.target.value),
            readOnly: locked,
            "data-limit": TEXT_LIMIT,
            error,
          });
          return (
            <li key={step.id}>
              <fieldset className="card step">
                <legend>Step {number}</legend>
                <TextAreaField label="Action" required={!isEmptyStep(step)} {...field("action")} />
                <TextAreaField label="Test data (optional)" {...field("data")} />
                <TextAreaField label="Expected result (optional)" {...field("expected")} />
                <div className="step-actions">
                  <button
                    type="button"
                    className="button"
                    id={buttonId(step.id, "up")}
                    aria-disabled={index === 0}
                    onClick={(event) => changeOnce(event, () => move(index, -1))}
                  >
                    Move up <span className="visually-hidden">step {number}</span>
                  </button>
                  <button
                    type="button"
                    className="button"
                    id={buttonId(step.id, "down")}
                    aria-disabled={number === steps.length}
                    onClick={(event) => changeOnce(event, () => move(index, 1))}
                  >
                    Move down <span className="visually-hidden">step {number}</span>
                  </button>
                  <button
                    type="button"
                    className="button"
                    aria-disabled={isFull}
                    onClick={(event) => changeOnce(event, () => add(number))}
                  >
                    Insert below <span className="visually-hidden">step {number}</span>
                  </button>
                  <button type="button" className="button" onClick={(event) => changeOnce(event, () => remove(index))}>
                    Remove <span className="visually-hidden">step {number}</span>
                  </button>
                </div>
              </fieldset>
            </li>
          );
        })}
      </ol>
      <button
        type="button"
        className="button"
        id="add-step"
        aria-disabled={isFull}
        onClick={(event) => changeOnce(event, () => add(steps.length))}
      >
        Add step
      </button>
      <p className="visually-hidden" role="status">
        {status}
      </p>
    </section>
  );
}
