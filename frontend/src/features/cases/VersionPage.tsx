import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router";
import { NotFound } from "../../components/NotFound";
import { Page } from "../../components/Page";
import { Loading } from "../../components/states";
import { ApiError } from "../../lib/api";
import { formatDateTime } from "../../lib/formats";
import { useProject } from "../../lib/projects";
import { caseQuery, versionQuery } from "./api";
import { CaseContent, CaseLoadError } from "./CaseContent";

/** One version of a case as it was saved. Nothing here can be changed. */
export function VersionPage() {
  const { caseKey = "", version = "" } = useParams();
  const project = useProject();
  const current = useQuery(caseQuery(project, caseKey));
  const stored = useQuery(versionQuery(project, caseKey, version));

  if (!current.data) {
    if (current.isPending) return <Loading label="Loading the test case" />;
    return <CaseLoadError error={current.error} onRetry={() => void current.refetch()} />;
  }
  const item = current.data;
  const caseUrl = `/p/${project.slug}/cases/${item.key}`;
  if (!stored.data) {
    if (stored.isPending) return <Loading label="Loading the test case" />;
    // 422 is for something in the address that is not a number.
    if (stored.error instanceof ApiError && [404, 422].includes(stored.error.status)) {
      return (
        <NotFound title="Version not found">
          <p>
            {item.key} has versions 1 to {item.version}.
          </p>
          <Link className="button" to={caseUrl}>
            Open the current version
          </Link>
        </NotFound>
      );
    }
    return <CaseLoadError error={stored.error} onRetry={() => void stored.refetch()} />;
  }
  const shown = stored.data;
  return (
    <Page title={`${item.key} version ${shown.version}`}>
      <p className="notice case-notice">
        {shown.version === item.version
          ? "This is the current version. "
          : `This is not the current version. ${item.key} is now at version ${item.version}. `}
        <Link to={caseUrl}>
          {shown.version === item.version ? "Open the test case" : "Open the current version"}
        </Link>
      </p>
      <p className="muted">
        Saved {formatDateTime(shown.created_at)} by {shown.created_by}
      </p>
      <section className="case-section" aria-labelledby="title">
        <h2 id="title">Title</h2>
        <p className="plain-text">{shown.title}</p>
      </section>
      <CaseContent preconditions={shown.preconditions} steps={shown.steps} />
    </Page>
  );
}
