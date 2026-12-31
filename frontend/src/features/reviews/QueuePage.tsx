import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { Link, useLocation } from "react-router";
import { Page } from "../../components/Page";
import { Empty, LoadError, Loading } from "../../components/states";
import { formatDateTime, timeAgo } from "../../lib/formats";
import { useProject, type Project } from "../../lib/projects";
import { PRIORITY_LABELS } from "../cases/api";
import { LoadMore } from "../shared-steps/LoadMore";
import { askQueue, useQueue, waitingCountQuery } from "./api";

/** In the menu, on every page of the project. */
export function WaitingCount({ project }: { project: Project }) {
  const { data: total } = useQuery(waitingCountQuery(project));
  const client = useQueryClient();
  const { pathname } = useLocation();
  const isQueue = pathname === `/p/${project.slug}/reviews`;
  // On another page, and on return to the tab or window. Never on a timer: a tab that is
  // left open would keep the server and the database awake.
  useEffect(() => {
    // The queue asks by itself, and brings the number along.
    if (!isQueue) askQueue(client, project);
  }, [client, project, pathname, isQueue]);
  useEffect(() => {
    const ask = () => {
      if (document.visibilityState === "visible") askQueue(client, project);
    };
    window.addEventListener("visibilitychange", ask);
    window.addEventListener("focus", ask);
    return () => {
      window.removeEventListener("visibilitychange", ask);
      window.removeEventListener("focus", ask);
    };
  }, [client, project]);
  if (!total) return null;
  return (
    <>
      <span className="count" aria-hidden="true">
        {total.toLocaleString("en")}
      </span>
      <span className="visually-hidden">, {total} waiting</span>
    </>
  );
}

export function QueuePage() {
  const project = useProject();
  const { list, items, total } = useQueue(project);
  const { refetch } = list;
  const { key } = useLocation();
  // Others submit and decide too, so opening it always asks, also with "Reviews" in the menu
  // while it is open.
  useEffect(() => void refetch({ cancelRefetch: false }), [refetch, key]);
  return (
    <Page title="Review queue">
      <p className="lead">Test cases that wait for a review, longest waiting first.</p>
      {list.isPending && <Loading label="Loading the review queue" />}
      {list.isError && !list.data && (
        <LoadError error={list.error} onRetry={() => void list.refetch()} />
      )}
      {list.data && items.length === 0 && (
        <Empty title="Nothing is waiting for review">
          <p>A test case comes here when someone submits it on its page.</p>
          <Link className="button" to={`/p/${project.slug}/cases`}>
            All test cases
          </Link>
        </Empty>
      )}
      {items.length > 0 && (
        <div className="table-wrap">
          {/* The roles, because some screen readers see no table in one that CSS lays out as blocks. */}
          <table className="case-table stacked" role="table">
            <thead role="rowgroup">
              <tr role="row">
                <th scope="col" role="columnheader">
                  Key
                </th>
                <th scope="col" role="columnheader">
                  Title
                </th>
                <th scope="col" role="columnheader">
                  Priority
                </th>
                <th scope="col" role="columnheader">
                  Version
                </th>
                <th scope="col" role="columnheader">
                  Last approved
                </th>
                <th scope="col" role="columnheader">
                  Submitted by
                </th>
                <th scope="col" role="columnheader">
                  Waiting since
                </th>
              </tr>
            </thead>
            <tbody role="rowgroup">
              {items.map((item) => (
                <tr role="row" key={item.key}>
                  <td role="cell" data-label="Key">
                    <code className="case-key">{item.key}</code>
                  </td>
                  <td role="cell" data-label="Title" className="case-title">
                    <Link to={item.key}>{item.title}</Link>
                  </td>
                  <td role="cell" data-label="Priority">
                    {PRIORITY_LABELS[item.priority]}
                  </td>
                  <td role="cell" data-label="Version">{item.version}</td>
                  <td role="cell" data-label="Last approved" className="nowrap">
                    {item.approved_version === null ? "Never" : `Version ${item.approved_version}`}
                  </td>
                  <td role="cell" data-label="Submitted by" className="name">
                    {item.submitted_by}
                  </td>
                  <td role="cell" data-label="Waiting since" className="last-change">
                    {timeAgo(item.submitted_at)}
                    <br />
                    <span className="muted">{formatDateTime(item.submitted_at)}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <LoadMore list={list} shown={items.length} total={total} />
    </Page>
  );
}
