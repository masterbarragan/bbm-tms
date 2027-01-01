import { request } from "../../lib/api";
import type { Project } from "../../lib/projects";
import { KIND_LABELS, PRIORITY_LABELS, STATUS_LABELS, casesUrl } from "../cases/api";

/** Where a column can go. The order is that of the list to choose from. */
export const TARGET_LABELS = {
  key: "Key",
  title: "Title",
  preconditions: "Preconditions",
  priority: "Priority",
  kind: "Kind",
  status: "Status",
  tags: "Tags, separated by commas",
  tag: "One tag with the name of the column",
  action: "Step: action",
  data: "Step: test data",
  expected: "Step: expected result",
  step: "Step: number",
};
export type Target = keyof typeof TARGET_LABELS | "suite";

/** Everything else takes only one column. */
export const TAKES_MANY: Target[] = ["preconditions", "tag"];

/** The fields that take one of a few values. */
export const VALUE_LABELS = {
  priority: PRIORITY_LABELS,
  kind: KIND_LABELS,
  status: STATUS_LABELS,
};
export type Listed = keyof typeof VALUE_LABELS;

export interface Mapping {
  columns: Record<string, Target>;
  values: Record<Listed, Record<string, string>>;
  key_prefix: string;
}

export interface ChosenFile {
  file_name: string;
  format: "csv" | "json";
  content: string;
}

export interface UnknownValue {
  field: Listed;
  value: string;
  cases: number;
  meaning: string | null;
}

export interface SuiteTag {
  path: string;
  tag: string;
  cases: number;
}

export interface RowError {
  row: number;
  message: string;
}

export type Outcome = "new" | "changed" | "unchanged" | "error";

export interface CasePlan {
  row: number;
  key: string | null;
  title: string;
  steps: number;
  outcome: Outcome;
  changes: string[];
  notes: string[];
  errors: RowError[];
}

export interface Preview {
  layout: "tms" | "qase" | "other";
  columns: { name: string; samples: string[] }[];
  mapping: Mapping;
  needs_title: boolean;
  unknown_values: UnknownValue[];
  unused_columns: { name: string; cases: number }[];
  /** Suites whose path is not a tag as it is. */
  suite_tags: SuiteTag[];
  suite_rows: number;
  skipped_rows: number;
  counts: Record<Outcome, number>;
  warnings: string[];
  /** New cases that get an automatic key. */
  without_key: number;
  cases: CasePlan[];
  preview_hash: string;
}

export interface ImportResult {
  created: number;
  updated: number;
  unchanged: number;
  errors: number;
  skipped: Pick<CasePlan, "row" | "key" | "title" | "errors">[];
}

/** Without a mapping, the server suggests one. */
export const loadPreview = (project: Project, file: ChosenFile, mapping?: Mapping) =>
  request<Preview>(`${casesUrl(project)}/import/preview`, {
    method: "POST",
    body: file.format === "csv" && mapping ? { ...file, mapping } : file,
  });

export const importCases = (
  project: Project,
  file: ChosenFile,
  shown: Preview,
  attempt: string,
  skipErrors: boolean,
) =>
  request<ImportResult>(`${casesUrl(project)}/import`, {
    method: "POST",
    headers: { "Idempotency-Key": attempt },
    body: {
      ...file,
      ...(file.format === "csv" && { mapping: shown.mapping }),
      preview_hash: shown.preview_hash,
      skip_errors: skipErrors,
    },
  });

/** Not `randomUUID`, which only exists on https and localhost. */
export const newAttempt = () =>
  [...crypto.getRandomValues(new Uint8Array(16))].map((n) => n.toString(16).padStart(2, "0")).join("");
