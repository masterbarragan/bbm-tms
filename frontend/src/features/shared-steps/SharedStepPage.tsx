import { useInfiniteQuery, useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { ConfirmDialog } from "../../components/Dialog";
import { Page } from "../../components/Page";
import { FormError, LoadError, Loading } from "../../components/states";
import { ApiError, request } from "../../lib/api";
import { keepFocusInPage } from "../../lib/focus";
import { countOf, formatDateTime } from "../../lib/formats";
import { clearPageNotice, setPageNotice } from "../../lib/notice";
import { useProject } from "../../lib/projects";
import { hasRole } from "../../lib/roles";
import { useBusy } from "../../lib/useBusy";
import { StepList } from "../cases/StepList";
import { LoadMore } from "./LoadMore";
import { SharedLoadError } from "./SharedLoadError";
import {
  allItems,
  sharedQuery,
  sharedUrl,
  useUpdateSharedSteps,
  usingCasesQuery,
  type SharedStep,
} from "./api";

export function SharedStepPage() {
  const { sharedId = "" } = useParams();
  const project = useProject();
  const found = useQuery(sharedQuery(project, sharedId));
  // Someone may have deleted it since it was loaded.
  const isGone = found.error instanceof ApiError && found.error.status === 404;
  if (found.data && !isGone) return <SharedStepView key={found.data.id} shared={found.data} />;
  if (found.isPending) return <Loading label="Loading the shared step" />;
  return <SharedLoadError error={found.error} onRetry={() => void found.refetch()} />;
}

function SharedStepView({ shared }: { shared: SharedStep }) {
  const project = useProject();
  const [deleting, setDeleting] = useState(false);
  const update = useUpdateSharedSteps();
  const navigate = useNavigate();
  const run = useBusy();
  const mayWrite = hasRole(project.role, "qa_engineer");
  const isLead = hasRole(project.role, "qa_lead");
  const move = useMutation({
    mutationFn: (action: "archive" | "restore") =>
      request<SharedStep>(`${sharedUrl(project, shared.id)}/${action}`, { method: "POST" }),
    onSuccess: update.changed,
  });
  const remove = useMutation({
    mutationFn: () => request(sharedUrl(project, shared.id), { method: "DELETE" }),
    onSuccess: () => {
      update.forgetLists();
      update.forgetClosed(shared.id);
    },
    // A case may use it by now.
    onError: () => update.reload(shared.id),
  });
  /** Also when the dialog was closed meanwhile, but nobody who left the page is taken away. */
  const deleteIt = () =>
    remove.mutateAsync(undefined, {
      onSuccess: async () => {
        // First to another page: this one has nothing left to show.
        await navigate(`/p/${project.slug}/shared-steps`, { replace: true, flushSync: true });
        update.forget(shared.id);
        setPageNotice(`${shared.name} was deleted.`);
      },
    });
  const mayDelete = isLead && !shared.was_used;
  // The Delete button goes away when a case uses it, maybe with the focus on it.
  const hadDelete = useRef(mayDelete);
  useEffect(() => {
    if (hadDelete.current && !mayDelete) keepFocusInPage();
    hadDelete.current = mayDelete;
  }, [mayDelete]);
  const action = shared.is_archived ? "restore" : "archive";

  return (
    <Page
      title={shared.name}
      actions={
        mayWrite && (
          <div className="page-actions">
            {!shared.is_archived && (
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
                if (event.detail >= 2) return;
                run(() =>
                  move.mutateAsync(action, {
                    onSuccess: () => {
                      clearPageNotice();
                      keepFocusInPage();
                    },
                  }),
                );
              }}
            >
              {shared.is_archived ? "Restore" : "Archive"}
            </button>
            {mayDelete && (
              <button type="button" className="button" onClick={() => {
                  if (!remove.isPending) remove.reset();
                  setDeleting(true);
                }}>
                Delete
              </button>
            )}
          </div>
        )
      }
    >
      <p className="back">
        <Link to={`/p/${project.slug}/shared-steps${shared.is_archived ? "?view=archived" : ""}`}>
          {shared.is_archived ? "Archived shared steps" : "All shared steps"}
        </Link>
      </p>
      <FormError error={move.error} />
      {/* Always there, because a live region added with its text may go unread. */}
      <div role="status">
        {shared.is_archived && (
          <p className="notice case-notice">
            This shared step is archived. Test cases that use it keep it, but it cannot be added to
            others, and has to be restored before anyone can change it.
          </p>
        )}
      </div>
      <dl className="facts">
        <div>
          <dt>Used in</dt>
          <dd>{countOf(shared.case_count, "case")}</dd>
        </div>
        <div>
          <dt>Created</dt>
          <dd>
            {formatDateTime(shared.created_at)} by {shared.created_by}
          </dd>
        </div>
        <div>
          <dt>Last change</dt>
          <dd>
            {formatDateTime(shared.updated_at)} by {shared.updated_by}
          </dd>
        </div>
      </dl>
      <section className="case-section" aria-labelledby="steps">
        <h2 id="steps">Steps</h2>
        <StepList steps={shared.steps} />
      </section>
      <WhereUsed shared={shared} />
      {isLead && shared.was_used && (
        <p className="hint where-used-hint">
          It cannot be deleted, because {shared.case_count > 0 ? "test cases use it" : "an earlier version of a test case used it"}.
          {!shared.is_archived && " Archive it when nobody should add it any more."}
        </p>
      )}
      {deleting && (
        <ConfirmDialog
          title={`Delete ${shared.name}?`}
          action="Delete shared step"
          pending={remove.isPending}
          error={<FormError error={remove.error} />}
          onConfirm={deleteIt}
          onClose={() => {
            setDeleting(false);
            keepFocusInPage();
          }}
        >
          <p>
            No test case has ever used it. It is deleted for everyone, and this cannot be undone.
          </p>
        </ConfirmDialog>
      )}
    </Page>
  );
}

function WhereUsed({ shared }: { shared: SharedStep }) {
  const project = useProject();
  const list = useInfiniteQuery(usingCasesQuery(project, shared.id));
  const cases = allItems(list.data, (item) => item.key);
  return (
    <section className="case-section" aria-labelledby="used">
      <h2 id="used">Where it is used</h2>
      {list.isPending && <Loading label="Loading the test cases" />}
      {list.isError && !list.data && (
        <LoadError error={list.error} onRetry={() => void list.refetch()} />
      )}
      {list.data && cases.length === 0 && <p className="muted">Not used in any case yet</p>}
      {cases.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Key</th>
                <th scope="col">Title</th>
              </tr>
            </thead>
            <tbody>
              {cases.map((item) => (
                <tr key={item.key}>
                  <td>
                    <code className="case-key">{item.key}</code>
                  </td>
                  <td className="case-title">
                    <Link to={`/p/${project.slug}/cases/${item.key}`}>{item.title}</Link>
                    {item.is_archived && <span className="muted"> (archived)</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <LoadMore list={list} shown={cases.length} total={list.data?.pages.at(-1)?.total} />
    </section>
  );
}
