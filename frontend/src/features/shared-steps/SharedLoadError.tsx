import { Link } from "react-router";
import { NotFound } from "../../components/NotFound";
import { LoadError } from "../../components/states";
import { ApiError } from "../../lib/api";
import { useProject } from "../../lib/projects";

/** For the pages of one shared step: it does not exist, or it could not be loaded. */
export function SharedLoadError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const project = useProject();
  // 422 is for something in the address that is not a number.
  if (!(error instanceof ApiError && [404, 422].includes(error.status))) {
    return <LoadError error={error} onRetry={onRetry} />;
  }
  return (
    <NotFound title="Shared step not found">
      <p>It may have been deleted, or it belongs to another project.</p>
      <Link className="button" to={`/p/${project.slug}/shared-steps`}>
        All shared steps
      </Link>
    </NotFound>
  );
}
