import { useMutation } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router";
import { ConfirmLeave } from "../../components/ConfirmLeave";
import { Page } from "../../components/Page";
import { Empty } from "../../components/states";
import { ApiError } from "../../lib/api";
import { readDraft, removeDraft, useKeepDraft } from "../../lib/draft";
import { useProject } from "../../lib/projects";
import { ROLE_LABELS, hasRole } from "../../lib/roles";
import { useSession } from "../../lib/session";
import { useUpdateCases } from "../cases/api";
import {
  importCases,
  loadPreview,
  newAttempt,
  type ChosenFile,
  type ImportResult,
  type Listed,
  type Mapping,
  type Preview,
} from "./api";
import { FileStep } from "./FileStep";
import { readFile } from "./files";
import { MappingStep } from "./MappingStep";
import { PreviewStep } from "./PreviewStep";
import { ResultStep } from "./ResultStep";

const STEPS = { file: "Choose a file", map: "Columns and values", preview: "Preview", result: "Result" };
type StepName = keyof typeof STEPS;

/** Kept when the session expires. Without the cases, which are checked again anyway. */
interface Draft {
  /** Null if it did not fit into the storage of the browser. */
  file: ChosenFile | null;
  fileName: string;
  shown: Preview;
  suggested: Mapping;
  mapping: Mapping;
  attempts: Record<string, string>;
  unanswered: string[];
}

/** One import. Doing the same again is only another attempt at it. */
const importId = (fileName: string, shown: Preview) => `${shown.preview_hash} ${fileName}`;

/**
 * Whether nothing was imported: "always" counts for every attempt at the same import, and
 * "now" only for this one. The server looks for an earlier attempt before it says the first.
 */
function nothingImported(error: unknown): "always" | "now" | null {
  if (!(error instanceof ApiError)) return null;
  if (["preview_outdated", "conflict"].includes(error.code)) return "always";
  if (error.code === "idempotency_key_reused") return null;
  return error.code === "busy" || (error.status >= 400 && error.status < 500) ? "now" : null;
}

const isSame = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

/**
 * The columns and values chosen for one file also fit another one with the same columns,
 * such as a corrected one. The prefix belongs to the keys of one file, so it only stays if
 * the user typed it. The message names what stays.
 */
function carryOver(mapping: Mapping, suggested: Mapping, next: Mapping, from: string) {
  const isTyped = mapping.key_prefix !== suggested.key_prefix;
  const prefix = isTyped ? mapping.key_prefix : next.key_prefix;
  const isChosen =
    !isSame(sorted(mapping.columns), sorted(next.columns)) || !isSame(mapping.values, next.values);
  const messages = [];
  if (isChosen) messages.push(`The columns and values that you chose for ${from} are kept.`);
  if (isTyped && prefix !== next.key_prefix) {
    messages.push(
      prefix
        ? `The prefix ${prefix} that you typed for ${from} is kept. Check that it fits this file.`
        : `Keys get no prefix, as you chose for ${from}.`,
    );
    if (next.key_prefix) messages.push(`The name of this file suggests ${next.key_prefix}.`);
  }
  return { mapping: { ...mapping, key_prefix: prefix }, message: messages.join(" ") };
}

const sorted = (columns: Mapping["columns"]) =>
  Object.entries(columns).sort(([a], [b]) => (a < b ? -1 : 1));

export function ImportPage() {
  const project = useProject();
  const mayImport = hasRole(project.role, "qa_lead");
  // Someone who loses the role meanwhile keeps the choices, and reads what the server says.
  const [couldImport] = useState(mayImport);
  return (
    <Page title="Import test cases">
      {mayImport || couldImport ? (
        <Wizard key={project.id} />
      ) : (
        <Empty title={`You cannot import test cases in ${project.name}`}>
          <p>
            Your role here is {ROLE_LABELS[project.role]}. QA leads and admins can import.
          </p>
          <Link className="button" to={`/p/${project.slug}/cases`}>
            All test cases
          </Link>
        </Empty>
      )}
    </Page>
  );
}

/** A value that the user has not been asked about yet. */
const newValues = (next: Preview, before: Preview | null) =>
  next.unknown_values.some(
    ({ field, value, meaning }) =>
      meaning === null &&
      !(
        before?.unknown_values.some((known) => known.field === field && known.value === value) &&
        columnOf(before.mapping, field) === columnOf(next.mapping, field)
      ),
  );

const columnOf = (mapping: Mapping, field: Listed) =>
  Object.keys(mapping.columns).find((name) => mapping.columns[name] === field);

const sameColumns = (a: Preview, b: Preview) =>
  isSame(
    a.columns.map(({ name }) => name),
    b.columns.map(({ name }) => name),
  );

function Wizard() {
  const project = useProject();
  const userId = useSession()?.user.id ?? 0;
  const place = `import.${project.id}`;
  const [kept] = useState(() => readDraft<Draft>(userId, place));
  const [step, setStep] = useState<StepName>(kept?.file?.format === "csv" ? "map" : "file");
  const [file, setFile] = useState(kept?.file ?? null);
  const [fileName, setFileName] = useState(kept?.fileName ?? "");
  /** The last answer of the server. What is imported is exactly what it shows. */
  const [shown, setShown] = useState(kept?.shown ?? null);
  /** What is chosen now, which can be further than `shown`. */
  const [mapping, setMapping] = useState(kept?.mapping ?? null);
  /** What the server suggested for this file, to see what the user changed. */
  const [suggested, setSuggested] = useState(kept?.suggested ?? null);
  /**
   * The Idempotency-Key of each import that was shown. Whoever comes back to the same one,
   * after an answer that got lost, imports it only once.
   */
  const [attempts, setAttempts] = useState(kept?.attempts ?? {});
  /**
   * The imports without an answer, so nobody knows whether they worked. One that is running
   * is among them, because the session can end before its answer is there.
   */
  const [unanswered, setUnanswered] = useState(kept?.unanswered ?? []);
  const [notice, setNotice] = useState(
    !kept
      ? ""
      : kept.file
        ? "Your file and what you chose are still here."
        : `${kept.fileName} was too large to keep while you were signed out. Choose it again. ` +
          "What you chose for it is still here.",
  );
  const [result, setResult] = useState<ImportResult | null>(null);
  const cases = useUpdateCases();
  const heading = useRef<HTMLHeadingElement>(null);
  const isFirst = useRef(true);
  useEffect(() => {
    if (isFirst.current) isFirst.current = false;
    else {
      window.scrollTo(0, 0);
      heading.current?.focus();
    }
  }, [step]);

  const isOpen = file !== null && result === null;
  const draft = useMemo<Draft | null>(
    () =>
      isOpen && file && shown && suggested && mapping
        ? {
            file,
            fileName,
            shown: { ...shown, cases: [] },
            suggested,
            mapping,
            attempts,
            unanswered,
          }
        : null,
    [isOpen, file, fileName, shown, suggested, mapping, attempts, unanswered],
  );
  const smaller = useMemo<Draft | null>(() => draft && { ...draft, file: null }, [draft]);
  useKeepDraft(userId, place, draft, smaller);

  function show(next: Preview, name: string) {
    setShown(next);
    const id = importId(name, next);
    setAttempts((all) => (id in all ? all : { ...all, [id]: newAttempt() }));
  }
  function go(next: StepName, message = "") {
    setNotice(message);
    setStep(next);
  }

  const open = useMutation({
    mutationFn: async (picked: File) => {
      const read = await readFile(picked);
      return { read, next: await loadPreview(project, read) };
    },
    onSuccess: ({ read, next }) => {
      // The same file with corrections. What was chosen for it still fits.
      const isAgain = shown !== null && read.format === "csv" && sameColumns(shown, next);
      const kept =
        isAgain && mapping && suggested
          ? carryOver(mapping, suggested, next.mapping, fileName)
          : { mapping: next.mapping, message: "" };
      setFile(read);
      setFileName(read.file_name);
      setSuggested(next.mapping);
      setMapping(kept.mapping);
      check.reset();
      apply.reset();
      show(next, read.file_name);
      if (read.format === "json") go("preview");
      else go("map", kept.message);
    },
  });
  const check = useMutation({
    mutationFn: (chosen: { file: ChosenFile; mapping: Mapping }) =>
      loadPreview(project, chosen.file, chosen.mapping),
  });
  const apply = useMutation({
    mutationFn: (chosen: { file: ChosenFile; shown: Preview; skipErrors: boolean }) =>
      importCases(project, chosen.file, chosen.shown, attempt, chosen.skipErrors),
    onSuccess: (done) => {
      // This also runs when the session ended meanwhile. The draft stays then, as a warning.
      setResult(done);
      cases.imported();
      go("result");
    },
  });

  const shownId = shown && importId(fileName, shown);
  /** Whether the import on screen, or another one, may have worked already. */
  const isRepeat = shownId !== null && !apply.isPending && unanswered.includes(shownId);
  const isOtherOpen = unanswered.some((id) => id !== shownId);
  /** What to say about it in the preview. After an error, the reason says it. */
  const lastImport =
    step !== "preview" || apply.error
      ? ""
      : isRepeat
        ? "The last import got no answer and may have worked. Importing now is safe: it does not import twice."
        : isOtherOpen
          ? "The last import got no answer and may have worked. Look at the test cases before you import again."
          : "";

  const attempt = (shown && attempts[importId(fileName, shown)]) ?? "";

  async function checkMapping() {
    if (!file || !mapping) return;
    const next = await check.mutateAsync({ file, mapping });
    apply.reset();
    show(next, file.file_name);
    if (newValues(next, shown)) {
      setNotice("The file has values that the TMS does not know. Choose what they mean.");
      return;
    }
    go("preview");
  }

  async function importAll(skipErrors: boolean) {
    if (!file || !shown) return;
    const id = importId(fileName, shown);
    const wasUnanswered = unanswered.includes(id);
    if (!wasUnanswered) setUnanswered((all) => [...all, id]);
    try {
      await apply.mutateAsync({ file, shown, skipErrors });
    } catch (error) {
      const isCertain = nothingImported(error);
      if (isCertain === "always" || (isCertain === "now" && !wasUnanswered)) {
        setUnanswered((all) => all.filter((other) => other !== id));
      }
      if (!(error instanceof ApiError && error.code === "preview_outdated")) return;
      // The reason stays on screen until the new preview is there, or cannot be loaded.
      const next = await check.mutateAsync({ file, mapping: shown.mapping });
      apply.reset();
      show(next, file.file_name);
      setNotice(
        "Nothing was imported, because test cases changed since the preview. This is a new preview.",
      );
      heading.current?.focus();
    }
  }

  function startAgain() {
    setFile(null);
    setShown(null);
    setMapping(null);
    setSuggested(null);
    setAttempts({});
    setUnanswered([]);
    setResult(null);
    open.reset();
    check.reset();
    apply.reset();
    go("file");
  }

  return (
    <>
      <ol className="wizard-steps">
        {Object.entries(STEPS).map(([name, label]) => (
          <li key={name} aria-current={name === step ? "step" : undefined}>
            {label}
          </li>
        ))}
      </ol>
      <h2 ref={heading} tabIndex={-1}>
        {STEPS[step]}
      </h2>
      <div role="status">
        {(notice || lastImport) && (
          <p className="notice wizard-notice">{notice || lastImport}</p>
        )}
      </div>
      {step === "file" && (
        <FileStep
          current={file?.file_name}
          isReading={open.isPending || check.isPending}
          error={open.error ?? check.error}
          onChoose={(picked) => open.mutateAsync(picked)}
          onContinue={() => {
            open.reset();
            // JSON has no columns to look at first.
            return file?.format === "json" ? checkMapping() : go("map");
          }}
        />
      )}
      {step === "map" && shown && mapping && (
        <MappingStep
          shown={shown}
          mapping={mapping}
          onChange={setMapping}
          isChecking={check.isPending}
          error={check.error}
          onCheck={checkMapping}
          onBack={() => go("file")}
        />
      )}
      {step === "preview" && shown && file && (
        <PreviewStep
          key={attempt}
          shown={shown}
          isChecking={check.isPending}
          isImporting={apply.isPending}
          mayBeThere={isOtherOpen}
          isRepeat={isRepeat}
          // An error of the check says nothing about the import.
          mayHaveWorked={
            !isRepeat || check.error || !apply.error
              ? null
              : nothingImported(apply.error)
                ? "before"
                : "now"
          }
          casesPage={`/p/${project.slug}/cases`}
          error={check.error ?? apply.error}
          onImport={importAll}
          onBack={() => go(file.format === "json" ? "file" : "map")}
        />
      )}
      {step === "result" && result && <ResultStep result={result} onAgain={startAgain} />}
      {isOpen && (
        <ConfirmLeave title="Leave the import?" onLeave={() => removeDraft(userId, place)}>
          {apply.isPending ? (
            <p>The import is running and may still finish. Look at the test cases before you import again.</p>
          ) : unanswered.length > 0 ? (
            <p>
              The last import got no answer and may have worked. Look at the test cases before you
              import again.
            </p>
          ) : (
            <p>Nothing was imported yet. You would have to choose the file and the columns again.</p>
          )}
        </ConfirmLeave>
      )}
    </>
  );
}
