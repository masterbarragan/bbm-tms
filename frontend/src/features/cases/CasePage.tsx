import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { ConfirmDialog } from "../../components/Dialog";
import { Page } from "../../components/Page";
import { FormError, LoadError, Loading } from "../../components/states";
import { request } from "../../lib/api";
import { keepFocusInPage } from "../../lib/focus";
import { formatDateTime } from "../../lib/formats";
import { clearPageNotice, setNotice } from "../../lib/notice";
import { useProject } from "../../lib/projects";
import { hasRole } from "../../lib/roles";
import { useBusy } from "../../lib/useBusy";
import {
  KIND_LABELS,
  PRIORITY_LABELS,
  STATUS_LABELS,
  caseQuery,
  casesUrl,
  useUpdateCases,
  versionsQuery,
  type TestCase,
} from "./api";
import { TagList } from "../tags/TagList";
import { CaseContent, CaseLoadError } from "./CaseContent";

export function CasePage() {
  const { caseKey = "" } = useParams();
  const project = useProject();
  const found = useQuery(caseQuery(project, caseKey));
  if (found.data) return <CaseView key={found.data.key} item={found.data} />;
  if (found.isPending) return <Loading label="Loading the test case" />;
  return <CaseLoadError error={found.error} onRetry={() => void found.refetch()} />;
}

function CaseView({ item }: { item: TestCase }) {
  const project = useProject();
  const [deleting, setDeleting] = useState(false);
  const cases = useUpdateCases();
  const run = useBusy();
  const mayWrite = hasRole(project.role, "qa_engineer");
  const move = useMutation({
    mutationFn: (action: "archive" | "restore") =>
      request<TestCase>(`${casesUrl(project, item.key)}/${action}`, { method: "POST" }),
    onSuccess: (saved) => {
      cases.moved(saved);
      clearPageNotice();
      keepFocusInPage();
    },
  });
  const mayDelete = hasRole(project.role, "qa_lead") && item.version === 1;
  // The Delete button goes away when the case gets a second version, maybe with the focus on it.
  const hadDelete = useRef(mayDelete);
  useEffect(() => {
    if (hadDelete.current && !mayDelete) keepFocusInPage();
    hadDelete.current = mayDelete;
  }, [mayDelete]);
  const action = item.is_archived ? "restore" : "archive";

  return (
    <Page
      title={`${item.key} ${item.title}`}
      actions={
        mayWrite && (
          <div className="page-actions">
            {!item.is_archived && (
              <Link className="button primary" to="edit">
                Edit
              </Link>
            )}
            <button
              type="button"
              className="button"
              aria-disabled={move.isPending}
              onClick={(event) => {
                // Archive turns into Restore under the pointer, so the second
                // click of a double click would undo the first.
                if (event.detail < 2) run(() => move.mutateAsync(action));
              }}
            >
              {item.is_archived ? "Restore" : "Archive"}
            </button>
            {mayDelete && (
              <button type="button" className="button" onClick={() => setDeleting(true)}>
                Delete
              </button>
            )}
          </div>
        )
      }
    >
      <p className="back">
        <Link to={`/p/${project.slug}/cases${item.is_archived ? "?view=archived" : ""}`}>
          {item.is_archived ? "Archived test cases" : "All test cases"}
        </Link>
      </p>
      <FormError error={move.error} />
      {/* Always there, because a live region added with its text may go unread. */}
      <div role="status">
        {item.is_archived && (
          <p className="notice case-notice">
            This test case is archived. It keeps its key and history, and has to be restored before
            anyone can change it.
          </p>
        )}
      </div>
      <dl className="facts">
        <Fact name="Priority" value={PRIORITY_LABELS[item.priority]} />
        <Fact name="Kind" value={KIND_LABELS[item.kind]} />
        <Fact name="Status" value={STATUS_LABELS[item.status]} />
        <Fact name="Version" value={String(item.version)} />
        <Fact
          name="Tags"
          value={item.tags.length > 0 ? <TagList tags={item.tags} linked /> : "No tags"}
        />
        <Fact name="Created" value={`${formatDateTime(item.created_at)} by ${item.created_by}`} />
        <Fact
          name="Last change"
          value={`${formatDateTime(item.updated_at)} by ${item.updated_by}`}
        />
      </dl>
      <CaseContent preconditions={item.preconditions} steps={item.steps} />
      <History item={item} />
      {deleting && (
        <DeleteDialog
          item={item}
          onClose={() => {
            setDeleting(false);
            keepFocusInPage();
          }}
        />
      )}
    </Page>
  );
}

function Fact({ name, value }: { name: string; value: ReactNode }) {
  return (
    <div>
      <dt>{name}</dt>
      <dd>{value}</dd>
    </div>
  );
}

function History({ item }: { item: TestCase }) {
  const project = useProject();
  const versions = useQuery(versionsQuery(project, item.key));
  return (
    <section className="case-section" aria-labelledby="history">
      <h2 id="history">Version history</h2>
      {versions.isPending && <Loading label="Loading the versions" />}
      {versions.isError && !versions.data && (
        <LoadError error={versions.error} onRetry={() => void versions.refetch()} />
      )}
      {versions.data && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Version</th>
                <th scope="col">Title</th>
                <th scope="col">Author</th>
                <th scope="col">Saved</th>
              </tr>
            </thead>
            <tbody>
              {versions.data.map((version) => (
                <tr key={version.version}>
                  <td className="nowrap">
                    <Link to={`versions/${version.version}`}>Version {version.version}</Link>
                    {version.version === item.version && " (current)"}
                  </td>
                  <td className="case-title">{version.title}</td>
                  <td>{version.created_by}</td>
                  <td>{formatDateTime(version.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function DeleteDialog({ item, onClose }: { item: TestCase; onClose: () => void }) {
  const project = useProject();
  const cases = useUpdateCases();
  const navigate = useNavigate();
  const remove = useMutation({
    mutationFn: () => request(casesUrl(project, item.key), { method: "DELETE" }),
    onSuccess: async () => {
      cases.forgetLists();
      // First to another page: this one has nothing left to show.
      await navigate(`/p/${project.slug}/cases`, { replace: true, flushSync: true });
      cases.forgetCase(item.key);
      setNotice(`${item.key} was deleted.`);
    },
    // It may have a new version by now.
    onError: () => cases.reload(item.key),
  });
  return (
    <ConfirmDialog
      title={`Delete ${item.key}?`}
      action="Delete test case"
      pending={remove.isPending}
      error={<FormError error={remove.error} />}
      onConfirm={() => remove.mutateAsync()}
      onClose={onClose}
    >
      <p className="plain-text">
        {item.key} {item.title}
      </p>
      <p>
        It is deleted for everyone, and this cannot be undone. Archive it instead if someone may
        need it again.
      </p>
    </ConfirmDialog>
  );
}
