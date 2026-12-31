import { useQuery } from "@tanstack/react-query";
import { Link, useParams, useSearchParams } from "react-router";
import { SelectField } from "../../components/Field";
import { NotFound } from "../../components/NotFound";
import { Page } from "../../components/Page";
import { Loading } from "../../components/states";
import { formatDateTime } from "../../lib/formats";
import { useProject } from "../../lib/projects";
import { versionsQuery } from "../cases/api";
import { CaseLoadError } from "../cases/CaseContent";
import { Changes } from "./Changes";

/** Any two versions of a case. Without them in the address, the last two. */
export function ComparePage() {
  const { caseKey = "" } = useParams();
  const key = caseKey.toUpperCase();
  const project = useProject();
  const [search, setSearch] = useSearchParams();
  const versions = useQuery(versionsQuery(project, key));
  const caseUrl = `/p/${project.slug}/cases/${key}`;

  if (!versions.data) {
    if (versions.isPending) return <Loading label="Comparing versions" />;
    return <CaseLoadError error={versions.error} onRetry={() => void versions.refetch()} />;
  }
  const latest = versions.data[0]?.version ?? 1;
  const to = search.get("to") ?? String(latest);
  const from = search.get("from") ?? String(Math.max(1, latest - 1));
  const exists = (version: string) => versions.data.some((item) => String(item.version) === version);
  if (!exists(from) || !exists(to)) {
    return (
      <NotFound title="Version not found">
        <p>{latest === 1 ? `${key} has only version 1.` : `${key} has versions 1 to ${latest}.`}</p>
        <Link className="button" to={caseUrl}>
          Open the test case
        </Link>
      </NotFound>
    );
  }
  const select = (name: "from" | "to", label: string, value: string) => (
    <SelectField
      label={label}
      name={name}
      value={value}
      onChange={(event) =>
        setSearch({ from, to, [name]: event.target.value }, { replace: true })
      }
    >
      {versions.data.map((item) => (
        <option key={item.version} value={item.version}>
          Version {item.version}, {formatDateTime(item.created_at)} by {item.created_by}
        </option>
      ))}
    </SelectField>
  );
  return (
    <Page title={`Compare versions of ${key}`}>
      <p className="back">
        <Link to={caseUrl}>Open the test case</Link>
      </p>
      <div className="compare-choice">
        {select("from", "From", from)}
        {select("to", "To", to)}
      </div>
      <div className="changes">
        <Changes
          key={`${from} ${to}`}
          caseKey={key}
          createdAt={versions.data.at(-1)?.created_at ?? ""}
          from={Number(from)}
          to={Number(to)}
        />
      </div>
    </Page>
  );
}
