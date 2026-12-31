import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { flushSync } from "react-dom";
import { Link, useNavigate, useParams } from "react-router";
import { ConfirmLeave } from "../../components/ConfirmLeave";
import { TextField } from "../../components/Field";
import { Form } from "../../components/Form";
import { Page } from "../../components/Page";
import { Empty, FormError, Loading } from "../../components/states";
import { ApiError, request } from "../../lib/api";
import { readDraft, removeDraft, useKeepDraft } from "../../lib/draft";
import { focusMain, keepFocusInPage } from "../../lib/focus";
import { countOf } from "../../lib/formats";
import { setPageNotice } from "../../lib/notice";
import { projectKey, useProject } from "../../lib/projects";
import { ROLE_LABELS, hasRole } from "../../lib/roles";
import { useSession } from "../../lib/session";
import { useBusy } from "../../lib/useBusy";
import {
  StepsEditor,
  namedByStep,
  newStep,
  stepFields,
  stepsToSave,
  type DraftEntry,
} from "../cases/StepsEditor";
import { SharedLoadError } from "./SharedLoadError";
import {
  NAME_LENGTH,
  STEPS_IN_SHARED,
  loadShared,
  sharedUrl,
  useUpdateSharedSteps,
  type SharedStep,
} from "./api";

type Part = "name" | "steps";
const PARTS: Part[] = ["name", "steps"];

interface Values {
  name: string;
  steps: DraftEntry[];
}

/** What is kept when the session expires. */
interface Draft {
  /** Null for a new shared step. */
  revision: number | null;
  started: Values;
  values: Values;
  own: Part[];
  changed: Part[];
}

const valuesOf = ({ name, steps }: SharedStep): Values => ({
  name,
  steps: steps.map((step) => newStep(step)),
});

const isSame = (a: Values, b: Values, part: Part) =>
  part === "name"
    ? a.name.trim() === b.name.trim()
    : JSON.stringify(stepsToSave(a.steps)) === JSON.stringify(stepsToSave(b.steps));

const pick = (from: Values, parts: Part[]) =>
  Object.fromEntries(parts.map((part) => [part, from[part]])) as Partial<Values>;

function savedMessage(saved: SharedStep & { updated_cases?: number }, revision: number | null) {
  if (revision === null) return `${saved.name} was created.`;
  if (saved.revision === revision) return `Nothing was changed in ${saved.name}.`;
  const count = saved.updated_cases ?? 0;
  if (count === 0) return `${saved.name} was saved. No test case got a new version.`;
  return `${saved.name} was saved. ${countOf(count, "test case")} got a new version.`;
}

export function NewSharedStepPage() {
  return (
    <WritersOnly>
      <Page title="New shared step">
        <SharedStepForm start={null} />
      </Page>
    </WritersOnly>
  );
}

export function EditSharedStepPage() {
  const { sharedId = "" } = useParams();
  return (
    <WritersOnly>
      <LoadForEditing key={sharedId} sharedId={sharedId} />
    </WritersOnly>
  );
}

/** Someone who loses the role while writing keeps the form, and so the text in it. */
function WritersOnly({ children }: { children: ReactNode }) {
  const project = useProject();
  const { sharedId } = useParams();
  const mayWrite = hasRole(project.role, "qa_engineer");
  const [couldWrite] = useState(mayWrite);
  if (mayWrite || couldWrite) return children;
  return (
    <Page title="Edit shared steps">
      <Empty title={`You cannot edit shared steps in ${project.name}`}>
        <p>Your role here is {ROLE_LABELS[project.role]}. A project admin can change it.</p>
        <Link className="button" to={`/p/${project.slug}/shared-steps${sharedId ? `/${sharedId}` : ""}`}>
          {sharedId ? "Open the shared step" : "All shared steps"}
        </Link>
      </Empty>
    </Page>
  );
}

function LoadForEditing({ sharedId }: { sharedId: string }) {
  const project = useProject();
  // Never from the cache: starting from an old revision ends in a conflict.
  const found = useQuery({
    queryKey: projectKey(project, "shared-step-edit", sharedId),
    queryFn: ({ signal }) => loadShared(project, sharedId, signal),
    staleTime: Infinity,
    gcTime: 0,
  });
  if (found.data) return <EditSharedStep loaded={found.data} />;
  if (found.isPending) return <Loading label="Loading the shared step" />;
  return <SharedLoadError error={found.error} onRetry={() => void found.refetch()} />;
}

function useRestore(id: number, onRestored: (restored: SharedStep) => void) {
  const project = useProject();
  const update = useUpdateSharedSteps();
  return useMutation({
    mutationFn: () => request<SharedStep>(`${sharedUrl(project, id)}/restore`, { method: "POST" }),
    onSuccess: (restored) => {
      update.changed(restored);
      onRestored(restored);
      keepFocusInPage();
    },
  });
}

function EditSharedStep({ loaded }: { loaded: SharedStep }) {
  const project = useProject();
  // Loading it again must not replace what the user is typing.
  const [start, setStart] = useState(loaded);
  const run = useBusy();
  const restore = useRestore(start.id, setStart);
  return (
    <Page title={`Edit ${start.name}`}>
      {start.is_archived ? (
        <Empty title="This shared step is archived">
          <p>Restore it to change it. It can then be added to test cases again.</p>
          <FormError error={restore.error} />
          <button
            type="button"
            className="button primary"
            aria-disabled={restore.isPending}
            onClick={() => run(() => restore.mutateAsync())}
          >
            Restore
          </button>
          <Link to={`/p/${project.slug}/shared-steps/${start.id}`}>Open the shared step</Link>
        </Empty>
      ) : (
        <SharedStepForm start={start} />
      )}
    </Page>
  );
}

function SharedStepForm({ start }: { start: SharedStep | null }) {
  const project = useProject();
  const [userId] = useState(useSession()?.user.id ?? 0);
  const place = `${project.id}.shared-step.${start?.id ?? "new"}`;
  const [draft] = useState(() => readDraft<Draft>(userId, place));
  /** The latest saved text known here. A part the user left alone follows it in `values`. */
  const [started, setStarted] = useState(
    () => draft?.started ?? (start ? valuesOf(start) : { name: "", steps: [newStep()] }),
  );
  const [values, setValues] = useState(draft?.values ?? started);
  const [revision, setRevision] = useState(draft ? draft.revision : (start?.revision ?? null));
  const [conflict, setConflict] = useState<SharedStep | null>(null);
  /** Parts that count as the user's since a conflict, whatever is in them. */
  const [own, setOwn] = useState<Part[]>(draft?.own ?? []);
  /** Parts that others changed meanwhile. */
  const [changed, setChanged] = useState<Part[]>(draft?.changed ?? []);
  const [caseCount, setCaseCount] = useState(start?.case_count ?? 0);
  const [saved, setSaved] = useState(false);
  const form = useRef<HTMLFormElement>(null);
  const update = useUpdateSharedSteps();
  const navigate = useNavigate();

  const isChanged = !saved && PARTS.some((part) => !isSame(values, started, part));
  useKeepDraft(
    userId,
    place,
    useMemo(
      (): Draft | null => (isChanged ? { revision, started, values, own, changed } : null),
      [isChanged, revision, started, values, own, changed],
    ),
  );

  /** Someone else saved first. What the user typed stays, and the rest follows. */
  function meet(theirs: SharedStep) {
    const latest = valuesOf(theirs);
    const isOwn = (part: Part) => own.includes(part) || !isSame(values, started, part);
    setOwn(PARTS.filter(isOwn));
    setChanged(PARTS.filter((part) => changed.includes(part) || !isSame(latest, started, part)));
    setStarted(latest);
    setValues((old) => ({ ...old, ...pick(latest, PARTS.filter((part) => !isOwn(part))) }));
    setCaseCount(theirs.case_count);
    setConflict(theirs);
  }

  const save = useMutation({
    mutationFn: async () => {
      const body = { name: values.name, steps: stepsToSave(values.steps) };
      try {
        return start
          ? await request<SharedStep>(sharedUrl(project, start.id), {
              method: "PATCH",
              body: { revision, ...body },
            })
          : await request<SharedStep>(sharedUrl(project), { method: "POST", body });
      } catch (error) {
        // One about a field, such as a name that is taken, needs no look at the latest version.
        const isAboutAll =
          error instanceof ApiError && error.status === 409 && error.details.length === 0;
        if (start && isAboutAll) meet(await loadShared(project, start.id));
        throw namedByStep(error, values.steps);
      }
    },
    onSuccess: (result) => {
      removeDraft(userId, place);
      update.changed(result);
    },
  });

  function submit() {
    // A second click can still arrive before the page of the shared step opens.
    if (saved) return;
    setConflict(null);
    return save.mutateAsync(undefined, {
      // Not called if the user has left the editor meanwhile.
      onSuccess: (result) => {
        // First nothing is unsaved any more, or leaving would ask.
        flushSync(() => setSaved(true));
        void navigate(`/p/${project.slug}/shared-steps/${result.id}`, {
          replace: true,
          flushSync: true,
        });
        focusMain();
        setPageNotice(savedMessage(result, revision));
      },
    });
  }

  function replaceTheirs(theirs: SharedStep) {
    flushSync(() => {
      setRevision(theirs.revision);
      setConflict(null);
    });
    form.current?.querySelector<HTMLButtonElement>("button[type=submit]")?.focus();
    form.current?.requestSubmit();
  }

  return (
    <Form ref={form} className="case-form" aria-label="Shared step" onSubmit={submit}>
      {draft && (
        <p className="notice" role="status">
          Your session ended before this was saved. Your text is back.
        </p>
      )}
      <TextField
        label="Name"
        name="name"
        hint="Say what the steps do, such as Sign in as a customer."
        data-limit={NAME_LENGTH}
        autoComplete="off"
        required
        value={values.name}
        onChange={(event) => {
          const name = event.target.value;
          setValues((before) => ({ ...before, name }));
        }}
        readOnly={save.isPending}
        error={save.error}
      />
      <StepsEditor
        steps={values.steps}
        onChange={(steps) => setValues((before) => ({ ...before, steps }))}
        locked={save.isPending}
        error={save.error}
        owner="shared step"
        most={STEPS_IN_SHARED}
      />
      {/* Always there, because a live region added with its text may go unread. */}
      <div role="status">
        {caseCount > 0 && (
          <p className="notice">
            <Effect count={caseCount} parts={PARTS.filter((part) => !isSame(values, started, part))} />
          </p>
        )}
      </div>
      {conflict ? (
        <ConflictPanel
          theirs={conflict}
          mine={values}
          changed={changed}
          own={own}
          onReplace={() => replaceTheirs(conflict)}
          onRestored={(restored) => {
            save.reset(); // It said that the shared step is archived.
            if (conflict.revision === (revision ?? 0) + 1 && restored.revision === conflict.revision + 1) {
              // Nothing else happened to it, so saving is safe again.
              setRevision(restored.revision);
              setConflict(null);
            } else {
              // Still named after whoever changed it, not after the user who restored it.
              meet({ ...restored, updated_by: conflict.updated_by });
            }
          }}
        />
      ) : (
        <FormError error={save.error} fields={["name", ...stepFields(values.steps)]} />
      )}
      <div className="form-actions">
        <button type="submit" className="button primary" aria-disabled={save.isPending}>
          {save.isPending ? "Saving" : start ? "Save" : "Create shared step"}
        </button>
        <Link className="button" to={`/p/${project.slug}/shared-steps${start ? `/${start.id}` : ""}`}>
          Cancel
        </Link>
      </div>
      {isChanged && (
        <ConfirmLeave title="Leave without saving?" onLeave={() => removeDraft(userId, place)}>
          <p>What you changed in this shared step is not saved, and is lost if you leave.</p>
        </ConfirmLeave>
      )}
    </Form>
  );
}

/** What saving will do to the test cases that use it. */
function Effect({ count, parts }: { count: number; parts: Part[] }) {
  const cases = countOf(count, "case");
  if (parts.includes("steps")) {
    return (
      <>
        <strong>This changes {cases}.</strong>{" "}
        {count === 1 ? "It gets" : "Each gets"} a new version with the new steps, also if it is
        archived. Earlier versions keep the old steps.
      </>
    );
  }
  if (parts.includes("name")) {
    return `The new name shows in ${cases}, without new versions.`;
  }
  return `Used in ${cases}. Changing the steps gives ${count === 1 ? "it" : "each of them"} a new version. A new name does not.`;
}

interface ConflictProps {
  theirs: SharedStep;
  mine: Values;
  changed: Part[];
  own: Part[];
  onReplace: () => void;
  onRestored: (restored: SharedStep) => void;
}

/** Shown in the form when someone else changed it first. Nothing typed is lost. */
function ConflictPanel({ theirs, mine, changed, own, onReplace, onRestored }: ConflictProps) {
  const project = useProject();
  const heading = useRef<HTMLHeadingElement>(null);
  const run = useBusy();
  useEffect(() => heading.current?.focus(), [theirs]);
  const restore = useRestore(theirs.id, onRestored);
  const isReplaced = (part: Part) => own.includes(part) && !isSame(mine, valuesOf(theirs), part);
  return (
    <section className="card conflict" aria-labelledby="conflict">
      <h2 id="conflict" ref={heading} tabIndex={-1}>
        {theirs.updated_by} {theirs.is_archived ? "archived" : "changed"} this shared step after you
        opened it
      </h2>
      <p>
        Your text is still here and is not saved yet.{" "}
        {theirs.is_archived
          ? "An archived shared step has to be restored before you can save."
          : "Look at the latest version first. If you replace it, the library keeps only yours."}
      </p>
      {changed.length > 0 && (
        <ul>
          {changed.includes("name") && (
            <li>
              The name was set to <strong>{theirs.name}</strong>
              {isReplaced("name") ? (
                <>
                  , and yours is <strong>{mine.name.trim()}</strong>. Yours replaces it.
                </>
              ) : (
                ". It stays that way unless you change it now."
              )}
            </li>
          )}
          {changed.includes("steps") && (
            <li>
              {isReplaced("steps")
                ? "The steps were changed too. Yours replace them, also in the test cases that use this shared step."
                : "The steps were changed. You had not changed them, so the form shows the latest ones."}
            </li>
          )}
        </ul>
      )}
      <FormError error={restore.error} />
      <div className="step-actions">
        <a
          className="button"
          href={`/p/${project.slug}/shared-steps/${theirs.id}`}
          target="_blank"
          // Without this the new tab does not know who is signed in here.
          rel="opener"
        >
          Open the latest version <span className="visually-hidden">in a new tab</span>
        </a>
        {theirs.is_archived ? (
          <button
            type="button"
            className="button"
            aria-disabled={restore.isPending}
            onClick={() => run(() => restore.mutateAsync())}
          >
            Restore
          </button>
        ) : (
          <button type="button" className="button danger" onClick={onReplace}>
            Replace with mine
          </button>
        )}
      </div>
    </section>
  );
}
