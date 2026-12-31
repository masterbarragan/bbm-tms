import { useQuery } from "@tanstack/react-query";
import { formatDateTime } from "../../lib/formats";
import { useProject } from "../../lib/projects";
import type { TestCase } from "../cases/api";
import { reviewsQuery } from "./api";

/** Who took the case out of the queue and why, where `ReviewState` does not say it. */
export function LastDecision({ item }: { item: TestCase }) {
  const project = useProject();
  const reviews = useQuery(reviewsQuery(project, item.key));
  const last = reviews.data?.find(({ action }) => action !== "commented");
  const { status } = item.review;
  const isShown =
    (status === "changes_requested" && last?.action === "changes_requested") ||
    (status === "none" && last?.action === "withdrawn");
  if (!last || !isShown) return null;
  return (
    <div>
      <p>
        {last.action === "withdrawn"
          ? `${last.created_by} took it back from the review`
          : `${last.created_by} asked for changes`}
        , {formatDateTime(last.created_at)}
      </p>
      {last.comment && <p className="plain-text">{last.comment}</p>}
    </div>
  );
}
