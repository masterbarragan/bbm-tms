import { useMutation, useQuery } from "@tanstack/react-query";
import { useMemo, useRef, useState, type ReactNode } from "react";
import { flushSync } from "react-dom";
import { Link, useNavigate, useParams } from "react-router";
import { ConfirmLeave } from "../../components/ConfirmLeave";
import { SelectField, TextAreaField, TextField } from "../../components/Field";
import { Form } from "../../components/Form";
import { Page } from "../../components/Page";
import { Empty, FormError, Loading } from "../../components/states";
import { ApiError, request } from "../../lib/api";
import { readDraft, removeDraft, useKeepDraft } from "../../lib/draft";
import { focusMain, keepFocusInPage } from "../../lib/focus";
import { CASE_KEY_FORMAT } from "../../lib/formats";
import { setPageNotice } from "../../lib/notice";
import { projectKey, useProject } from "../../lib/projects";
import { ROLE_LABELS, hasRole } from "../../lib/roles";
import { useSession } from "../../lib/session";
import { useBusy } from "../../lib/useBusy";
import {
  DETAILS,
  KIND_LABELS,
  PRIORITY_LABELS,
  STATUS_LABELS,
  casesUrl,
  isSameDetail,
  isShared,
  loadCase,
  useUpdateCases,
  type Detail,
  type TestCase,
} from "./api";
import { TagPicker } from "../tags/TagPicker";
import { withTyped } from "../tags/api";
import { CaseLoadError } from "./CaseContent";
import { ConflictPanel } from "./ConflictPanel";
import {
  StepsEditor,
  namedByStep,
  newEntry,
  newStep,
  stepFields,
  stepsToSave,
  type DraftEntry,
} from "./StepsEditor";

interface Values extends Pick<TestCase, "title" | "preconditions" | Detail> {
  key: string;
  /** Typed, but not added to `tags` yet. It counts when saving. */
  tagText: string;
  steps: DraftEntry[];
}

/** In the whole case, with the steps of shared steps. */
const MAX_STEPS = 100;

/** The saved case that the next save goes on top of. */
export type Base = Pick<TestCase, "revision" | "version" | "created_at">;

const baseOf = ({ revision, version, created_at }: TestCase): Base => ({
  revision,
  version,
  created_at,
});

/** What is kept when the session expires. */
interface Draft {
  /** Null for a new case. */
  base: Base | null;
  started: Values;
  values: Values;
  own: Detail[];
  changed: Detail[];
  /** Not in a draft from before test cases had shared steps. */
  refreshed?: string[];
}

const emptyValues = (): Values => ({
  key: "",
  title: "",
  preconditions: "",
  steps: [newStep()],
  priority: "medium",
  kind: "manual",
  status: "draft",
  tags: [],
  tagText: "",
});

const valuesOf = (item: TestCase): Values => ({
  key: item.key,
  title: item.title,
  preconditions: item.preconditions,
  steps: item.steps.map(newEntry),
  priority: item.priority,
  kind: item.kind,
  status: item.status,
  tags: item.tags,
  tagText: "",
});

/** The details as they would be saved now. */
const detailsOf = (values: Values): Pick<TestCase, Detail> => ({
  priority: values.priority,
  kind: values.kind,
  status: values.status,
  tags: withTyped(values.tags, values.tagText).sort(),
});

const toSave = (values: Values) => ({
  title: values.title,
  preconditions: values.preconditions,
  ...detailsOf(values),
  steps: stepsToSave(values.steps),
});

const fingerprint = (values: Values) => JSON.stringify([values.key.trim(), toSave(values)]);

const pickDetails = (from: Pick<TestCase, Detail>, names: Detail[]) =>
  Object.fromEntries(names.map((name) => [name, from[name]])) as Partial<Pick<TestCase, Detail>>;

function savedMessage(saved: TestCase, base: Base | null) {
  if (saved.revision === base?.revision) return `Nothing was changed in ${saved.key}.`;
  if (saved.version === base?.version) {
    return `The details of ${saved.key} were saved, without a new version.`;
  }
  return `${saved.key} was saved as version ${saved.version}.`;
}

export function NewCasePage() {
  return (
    <WritersOnly>
      <Page title="New test case">
        <CaseForm start={null} />
      </Page>
    </WritersOnly>
  );
}

export function EditCasePage() {
  const { caseKey = "" } = useParams();
  return (
    <WritersOnly>
      <LoadForEditing key={caseKey.toUpperCase()} caseKey={caseKey} />
    </WritersOnly>
  );
}

/** Someone who loses the role while writing keeps the form, and so the text in it. */
function WritersOnly({ children }: { children: ReactNode }) {
  const project = useProject();
  const { caseKey } = useParams();
  const mayWrite = hasRole(project.role, "qa_engineer");
  const [couldWrite] = useState(mayWrite);
  if (mayWrite || couldWrite) return children;
  return (
    <Page title="Edit test cases">
      <Empty title={`You cannot edit test cases in ${project.name}`}>
        <p>Your role here is {ROLE_LABELS[project.role]}. A project admin can change it.</p>
        <Link className="button" to={`/p/${project.slug}/cases${caseKey ? `/${caseKey}` : ""}`}>
          {caseKey ? "Open the test case" : "All test cases"}
        </Link>
      </Empty>
    </Page>
  );
}

function LoadForEditing({ caseKey }: { caseKey: string }) {
  const project = useProject();
  // Never from the cache: starting from an old revision ends in a conflict.
  const found = useQuery({
    queryKey: projectKey(project, "case-edit", caseKey),
    queryFn: ({ signal }) => loadCase(project, caseKey, signal),
    staleTime: Infinity,
    gcTime: 0,
  });
  if (found.data) return <EditCase loaded={found.data} />;
  if (found.isPending) return <Loading label="Loading the test case" />;
  return <CaseLoadError error={found.error} onRetry={() => void found.refetch()} />;
}

function EditCase({ loaded }: { loaded: TestCase }) {
  const project = useProject();
  // Loading the case again must not replace what the user is typing.
  const [start, setStart] = useState(loaded);
  const cases = useUpdateCases();
  const run = useBusy();
  const restore = useMutation({
    mutationFn: () =>
      request<TestCase>(`${casesUrl(project, start.key)}/restore`, { method: "POST" }),
    onSuccess: (restored) => {
      cases.moved(restored);
      setStart(restored);
      keepFocusInPage();
    },
  });
  return (
    <Page title={`Edit ${start.key}`}>
      {start.is_archived ? (
        <Empty title="This test case is archived">
          <p>Restore it to change it. It then appears in the normal list again.</p>
          <FormError error={restore.error} />
          <button
            type="button"
            className="button primary"
            aria-disabled={restore.isPending}
            onClick={() => run(() => restore.mutateAsync())}
          >
            Restore
          </button>
          <Link to={`/p/${project.slug}/cases/${start.key}`}>Open the test case</Link>
        </Empty>
      ) : (
        <CaseForm start={start} />
      )}
    </Page>
  );
}

/** The server counts the tags too. Here they share one field. */
function namedByField(error: unknown, steps: DraftEntry[]) {
  if (!(error instanceof ApiError)) return error;
  const details = error.details.map((detail) =>
    detail.field.startsWith("tags.") ? { ...detail, field: "tags" } : detail,
  );
  return namedByStep(new ApiError(error.status, error.code, error.message, details), steps);
}

function CaseForm({ start }: { start: TestCase | null }) {
  const project = useProject();
  const [userId] = useState(useSession()?.user.id ?? 0);
  const place = `${project.id}.${start?.key ?? "new"}`;
  const [draft] = useState(() => {
    const kept = readDraft<Draft>(userId, place);
    if (!kept) return null;
    // It may be from before test cases had tags.
    const tags = start?.tags ?? [];
    const complete = (old: Values): Values => ({ ...old, tags: old.tags ?? tags, tagText: old.tagText ?? "" });
    return { ...kept, started: complete(kept.started), values: complete(kept.values) };
  });
  /**
   * The content the user started from, with the latest details known here. A
   * detail the user left alone follows them in `values`.
   */
  const [started, setStarted] = useState(
    () => draft?.started ?? (start ? valuesOf(start) : emptyValues()),
  );
  const [values, setValues] = useState(draft?.values ?? started);
  const [base, setBase] = useState(draft ? draft.base : start && baseOf(start));
  const [conflict, setConflict] = useState<TestCase | null>(null);
  /** Details that count as the user's since a conflict, whatever value they get. */
  const [own, setOwn] = useState(draft?.own ?? []);
  /** Details that others changed meanwhile. */
  const [changed, setChanged] = useState(draft?.changed ?? []);
  /** Shared steps in the form whose text others changed meanwhile, by name. */
  const [refreshed, setRefreshed] = useState(draft?.refreshed ?? []);
  const [saved, setSaved] = useState(false);
  const form = useRef<HTMLFormElement>(null);
  const cases = useUpdateCases();
  const navigate = useNavigate();

  const isChanged = !saved && fingerprint(values) !== fingerprint(started);
  useKeepDraft(
    userId,
    place,
    useMemo(
      (): Draft | null => (isChanged ? { base, started, values, own, changed, refreshed } : null),
      [isChanged, base, started, values, own, changed, refreshed],
    ),
  );

  /** Someone else saved first. Content is never merged, so all typed text stays. */
  function meet(theirs: TestCase) {
    const [mine, before] = [detailsOf(values), detailsOf(started)];
    const isOwn = (name: Detail) => own.includes(name) || !isSameDetail(mine, before, name);
    const latest = pickDetails(theirs, DETAILS.filter((name) => !isOwn(name)));
    setOwn(DETAILS.filter(isOwn));
    setChanged(
      DETAILS.filter((name) => changed.includes(name) || !isSameDetail(theirs, before, name)),
    );
    setStarted((old) => ({ ...old, ...pickDetails(theirs, [...DETAILS]) }));
    // The text of a shared step is nobody's here: saving always takes the latest.
    const shared = new Map(theirs.steps.filter(isShared).map((step) => [step.shared_step_id, step]));
    const names = values.steps.flatMap((entry) => {
      const now = isShared(entry) && shared.get(entry.shared_step_id);
      return now && JSON.stringify(now.steps) !== JSON.stringify(entry.steps) ? [now.name] : [];
    });
    setRefreshed((old) => [...new Set([...old, ...names])]);
    setValues((old) => ({
      ...old,
      ...latest,
      steps: old.steps.map((entry) =>
        isShared(entry) ? { ...entry, ...shared.get(entry.shared_step_id) } : entry,
      ),
    }));
    setConflict(theirs);
  }

  const save = useMutation({
    mutationFn: async () => {
      const key = values.key.trim();
      try {
        return start
          ? await request<TestCase>(casesUrl(project, start.key), {
              method: "PATCH",
              body: { revision: base?.revision, ...toSave(values) },
            })
          : await request<TestCase>(casesUrl(project), {
              method: "POST",
              body: { ...(key && { key }), ...toSave(values) },
            });
      } catch (error) {
        // One about a field, such as an archived shared step, is not about the case itself.
        const isAboutCase =
          error instanceof ApiError && error.status === 409 && error.details.length === 0;
        if (start && isAboutCase) {
          meet(await loadCase(project, start.key));
        }
        throw namedByField(error, values.steps);
      }
    },
    onSuccess: (result) => {
      removeDraft(userId, place);
      if (start) cases.changed(result);
      else cases.moved(result);
    },
  });

  function submit() {
    // A second click can still arrive before the page of the case opens.
    if (saved) return;
    setConflict(null);
    return save.mutateAsync(undefined, {
      // Not called if the user has left the editor meanwhile.
      onSuccess: (result) => {
        // First nothing is unsaved any more, or leaving would ask.
        flushSync(() => setSaved(true));
        void navigate(`/p/${project.slug}/cases/${result.key}`, { replace: true, flushSync: true });
        focusMain();
        setPageNotice(savedMessage(result, base));
      },
    });
  }

  function replaceTheirs(theirs: TestCase) {
    flushSync(() => {
      setBase(baseOf(theirs));
      setConflict(null);
    });
    form.current?.querySelector<HTMLButtonElement>("button[type=submit]")?.focus();
    form.current?.requestSubmit();
  }

  const set = <K extends keyof Values>(name: K, value: Values[K]) =>
    setValues((before) => ({ ...before, [name]: value }));
  const field = (name: "key" | "title" | "preconditions") => ({
    name,
    value: values[name],
    onChange: (event: { target: { value: string } }) => set(name, event.target.value),
    readOnly: save.isPending,
    error: save.error,
  });
  const choice = (name: "priority" | "kind" | "status") => ({
    name,
    value: values[name],
    onChange: (event: { target: { value: string } }) => {
      set(name, event.target.value as never);
      // With the latest value in view, any choice is one the user made.
      if (conflict) setOwn((before) => [...new Set([...before, name])]);
    },
    disabled: save.isPending,
    error: save.error,
  });
  const mine = detailsOf(values);
  const fields = [
    "key",
    "tags",
    "title",
    "preconditions",
    "priority",
    "kind",
    "status",
    ...stepFields(values.steps),
  ];

  return (
    <Form ref={form} className="case-form" aria-label="Test case" onSubmit={submit}>
      {draft && (
        <p className="notice" role="status">
          Your session ended before this was saved. Your text is back.
        </p>
      )}
      <TextField label="Title" data-limit={200} autoComplete="off" required {...field("title")} />
      {!start && (
        <TextField
          label="Key (optional)"
          hint="Leave it empty to get the next free one, such as TC-1. It cannot be changed later."
          data-limit={50}
          autoComplete="off"
          {...CASE_KEY_FORMAT}
          {...field("key")}
        />
      )}
      <div className="choices">
        <SelectField label="Priority" {...choice("priority")}>
          <Options labels={PRIORITY_LABELS} />
        </SelectField>
        <SelectField label="Kind" {...choice("kind")}>
          <Options labels={KIND_LABELS} />
        </SelectField>
        <SelectField label="Status" {...choice("status")}>
          <Options labels={STATUS_LABELS} />
        </SelectField>
      </div>
      <TagPicker
        label="Tags (optional)"
        hint="Such as smoke or payments. Type one and press Enter. A change of tags makes no new version."
        name="tags"
        tags={values.tags}
        text={values.tagText}
        onChange={(tags, tagText) => {
          setValues((before) => ({ ...before, tags, tagText }));
          if (conflict) setOwn((before) => [...new Set([...before, "tags" as const])]);
        }}
        locked={save.isPending}
        error={save.error}
      />
      <TextAreaField
        label="Preconditions (optional)"
        hint="What has to be ready before the first step."
        data-limit={5000}
        {...field("preconditions")}
      />
      <StepsEditor
        steps={values.steps}
        onChange={(steps) => set("steps", steps)}
        locked={save.isPending}
        error={save.error}
        owner="test case"
        most={MAX_STEPS}
      />
      {conflict ? (
        <ConflictPanel
          theirs={conflict}
          followed={changed.filter((name) => !own.includes(name))}
          replaced={changed.filter((name) => !isSameDetail(conflict, mine, name))}
          refreshed={refreshed}
          mine={mine}
          base={base}
          onReplace={() => replaceTheirs(conflict)}
          onRestored={(restored, onlyArchived) => {
            cases.moved(restored);
            save.reset(); // It said that the case is archived.
            if (onlyArchived) {
              setBase(baseOf(restored));
              setConflict(null);
            } else {
              // Still named after whoever changed it, not after the user who restored it.
              meet({ ...restored, updated_by: conflict.updated_by });
            }
            keepFocusInPage();
          }}
        />
      ) : (
        <FormError error={save.error} fields={fields} />
      )}
      <div className="form-actions">
        <button type="submit" className="button primary" aria-disabled={save.isPending}>
          {save.isPending ? "Saving" : start ? "Save" : "Create test case"}
        </button>
        <Link className="button" to={`/p/${project.slug}/cases${start ? `/${start.key}` : ""}`}>
          Cancel
        </Link>
      </div>
      {isChanged && (
        <ConfirmLeave
          title="Leave without saving?"
          onLeave={() => removeDraft(userId, place)}
        >
          <p>What you changed in this test case is not saved, and is lost if you leave.</p>
        </ConfirmLeave>
      )}
    </Form>
  );
}

function Options({ labels }: { labels: Record<string, string> }) {
  return Object.entries(labels).map(([value, label]) => (
    <option key={value} value={value}>
      {label}
    </option>
  ));
}
