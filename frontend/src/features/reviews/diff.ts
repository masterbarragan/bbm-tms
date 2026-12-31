import { isShared, type CaseStep, type Step } from "../cases/api";

export interface Piece {
  mark: "same" | "removed" | "added";
  text: string;
}

/** Texts with less in common are shown one after the other, not mixed word by word. */
const ALIKE = 0.3;
/** Steps with less in common are not the same step any more. */
const SAME_STEP = 0.5;
/** More marks than this in one text are harder to read than both texts one after the other. */
const MAX_PIECES = 150;
/** Enough of a text to recognise a step by. */
const RECOGNISE = 800;

/**
 * What one comparison may cost. Comparing takes time for each pair of words, and showing it
 * for each mark. Once it is used up, the texts that are left are marked as a whole, so that
 * the longest case there can be does not freeze the page.
 */
export class Budget {
  pairs = 6_000_000;
  pieces = 3000;
  /** Some text was marked as a whole for this reason. */
  isShort = false;
}

const splitWords = (text: string) => text.match(/\s+|[\p{L}\p{N}_]+|[^\s\p{L}\p{N}_]/gu) ?? [];

function countWords(text: string) {
  const counts = new Map<string, number>();
  for (const word of splitWords(text)) {
    if (word.trim()) counts.set(word, (counts.get(word) ?? 0) + 1);
  }
  return counts;
}

const sum = (counts: Map<string, number>) => [...counts.values()].reduce((a, b) => a + b, 0);

/** How many of the words are in both, from 0 to 1. The order does not count. */
function likeness(a: Map<string, number>, b: Map<string, number>) {
  let shared = 0;
  for (const [word, count] of a) shared += Math.min(count, b.get(word) ?? 0);
  return (2 * shared) / (sum(a) + sum(b) || 1);
}

/** How many items are the same at the start and at the end. */
function sameEnds<T>(before: T[], after: T[], isSame: (a: T, b: T) => boolean) {
  const most = Math.min(before.length, after.length);
  let start = 0;
  while (start < most && isSame(before[start] as T, after[start] as T)) start++;
  let end = 0;
  while (end < most - start && isSame(before.at(-1 - end) as T, after.at(-1 - end) as T)) end++;
  return { start, end };
}

interface Pair<T> {
  before?: T;
  after?: T;
}

/** Lines up two lists at the lowest cost. Leaving one item out costs 1. */
function align<T>(
  before: T[],
  after: T[],
  isSame: (a: T, b: T) => boolean,
  cost: (a: T, b: T) => number,
): Pair<T>[] {
  const { start, end } = sameEnds(before, after, isSame);
  const a = before.slice(start, before.length - end);
  const b = after.slice(start, after.length - end);
  const width = b.length + 1;
  /** The cost of what is left from the items at `i` and `j` on. */
  const rest = new Float32Array((a.length + 1) * width);
  for (let i = a.length; i >= 0; i--) {
    for (let j = b.length; j >= 0; j--) {
      if (i === a.length || j === b.length) {
        rest[i * width + j] = a.length - i + (b.length - j);
        continue;
      }
      const both = cost(a[i] as T, b[j] as T) + (rest[(i + 1) * width + j + 1] as number);
      const without = 1 + Math.min(rest[(i + 1) * width + j] as number, rest[i * width + j + 1] as number);
      rest[i * width + j] = Math.min(both, without);
    }
  }
  const middle: Pair<T>[] = [];
  let i = 0;
  let j = 0;
  while (i < a.length || j < b.length) {
    const here = rest[i * width + j] as number;
    const skipBefore = i < a.length ? 1 + (rest[(i + 1) * width + j] as number) : Infinity;
    const skipAfter = j < b.length ? 1 + (rest[i * width + j + 1] as number) : Infinity;
    // Rounding makes the numbers differ a little, so take the better one and not the equal one.
    if (i < a.length && j < b.length && here < Math.min(skipBefore, skipAfter) - 1e-4) {
      middle.push({ before: a[i++], after: b[j++] });
    } else if (skipBefore <= skipAfter) {
      middle.push({ before: a[i++] });
    } else {
      middle.push({ after: b[j++] });
    }
  }
  const unchanged = (from: number, to: number, shift: number) =>
    before.slice(from, to).map((item, index) => ({ before: item, after: after[from + index + shift] }));
  return [
    ...unchanged(0, start, 0),
    ...middle,
    ...unchanged(before.length - end, before.length, after.length - before.length),
  ];
}

/** The words of both texts in one row, each marked as removed, added or in both. */
export function diffText(before: string, after: string, budget = new Budget()): Piece[] {
  const pieces: Piece[] = [];
  const push = (mark: Piece["mark"], text: string) => {
    if (!text) return;
    const last = pieces.at(-1);
    if (last?.mark === mark) last.text += text;
    else pieces.push({ mark, text });
  };
  if (before === after) {
    push("same", before);
    return pieces;
  }
  const a = splitWords(before);
  const b = splitWords(after);
  const whole = (): Piece[] => {
    const both: Piece[] = [
      { mark: "removed", text: before },
      { mark: "added", text: after },
    ];
    return both.filter(({ text }) => text);
  };
  if (likeness(countWords(before), countWords(after)) < ALIKE) return whole();
  const isSame = (one: string, other: string) => one === other;
  const { start, end } = sameEnds(a, b, isSame);
  const size = (a.length - start - end) * (b.length - start - end);
  if (size > budget.pairs) {
    budget.isShort = true;
    return whole();
  }
  budget.pairs -= size;
  const pairs = align(a, b, isSame, (one, other) => (one === other ? 0 : Infinity));
  let removed = "";
  let added = "";
  pairs.forEach((pair, index) => {
    const next = pairs[index + 1];
    const isBetween =
      (removed || added) && next && (next.before === undefined || next.after === undefined);
    if (pair.before === undefined || pair.after === undefined) {
      removed += pair.before ?? "";
      added += pair.after ?? "";
    } else if (isBetween && !pair.before.trim()) {
      // "Pay now" to "Send later" reads better as one change than as two around a space.
      removed += pair.before;
      added += pair.after;
    } else {
      push("removed", removed);
      push("added", added);
      push("same", pair.before);
      removed = added = "";
    }
  });
  push("removed", removed);
  push("added", added);
  if (pieces.length > Math.min(MAX_PIECES, budget.pieces)) {
    budget.isShort = true;
    return whole();
  }
  budget.pieces -= pieces.length;
  return pieces;
}

/** One step with the number it has in its version. */
export interface NumberedStep extends Step {
  number: number;
  /** The shared step it belongs to. */
  shared: { id: number; name: string } | null;
}

export interface StepChange {
  mark: "same" | "changed" | "removed" | "added";
  before?: NumberedStep;
  after?: NumberedStep;
}

/** Every step counts, also the ones inside shared steps. */
export const numberSteps = (entries: CaseStep[]): NumberedStep[] =>
  entries
    .flatMap((entry): Omit<NumberedStep, "number">[] =>
      isShared(entry)
        ? entry.steps.map((step) => ({
            ...step,
            shared: { id: entry.shared_step_id, name: entry.name },
          }))
        : [{ ...entry, shared: null }],
    )
    .map((step, index) => ({ ...step, number: index + 1 }));

const isSameText = (a: Step, b: Step) =>
  a.action === b.action && a.data === b.data && a.expected === b.expected;
const isSameStep = (a: NumberedStep, b: NumberedStep) =>
  isSameText(a, b) && a.shared?.id === b.shared?.id;

export function diffSteps(before: CaseStep[], after: CaseStep[]): StepChange[] {
  const words = new Map<NumberedStep, Map<string, number>>();
  const wordsOf = (step: NumberedStep) => {
    const known =
      words.get(step) ??
      countWords(
        [step.action, step.data, step.expected].map((text) => text.slice(0, RECOGNISE)).join("\n"),
      );
    words.set(step, known);
    return known;
  };
  const cost = (a: NumberedStep, b: NumberedStep) => {
    if (isSameStep(a, b)) return 0;
    const alike = isSameText(a, b) ? 1 : likeness(wordsOf(a), wordsOf(b));
    // Always less than removing one step and adding another, and more than no change.
    return alike < SAME_STEP ? Infinity : 0.2 + (1 - alike);
  };
  return align(numberSteps(before), numberSteps(after), isSameStep, cost).map((pair) => {
    if (!pair.after) return { mark: "removed", ...pair };
    if (!pair.before) return { mark: "added", ...pair };
    return { mark: isSameStep(pair.before, pair.after) ? "same" : "changed", ...pair };
  });
}

export interface ComparedStep extends StepChange {
  /** Only for a step that is in both versions. */
  pieces: Record<keyof Step, Piece[]> | null;
}

type Content = { title: string; preconditions: string; steps: CaseStep[] };

export function diffVersions(before: Content, after: Content) {
  const budget = new Budget();
  const title = diffText(before.title, after.title, budget);
  const preconditions = diffText(before.preconditions, after.preconditions, budget);
  const steps = diffSteps(before.steps, after.steps).map((step): ComparedStep => {
    const { before: was, after: is } = step;
    if (!was || !is) return { ...step, pieces: null };
    const compare = (field: keyof Step) => diffText(was[field], is[field], budget);
    return {
      ...step,
      pieces: { action: compare("action"), data: compare("data"), expected: compare("expected") },
    };
  });
  return { title, preconditions, steps, isShort: budget.isShort };
}
