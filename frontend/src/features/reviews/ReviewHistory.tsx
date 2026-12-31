import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Link } from "react-router";
import { LoadError, Loading } from "../../components/states";
import { formatDateTime } from "../../lib/formats";
import { useProject } from "../../lib/projects";
import { reviewsQuery, type Review } from "./api";

const DID: Record<Review["action"], [string, string]> = {
  submitted: ["submitted", "for review"],
  commented: ["commented on", ""],
  changes_requested: ["asked for changes to", ""],
  approved: ["approved", ""],
  withdrawn: ["took", "back from the review"],
};

/** Everything that happened in the reviews of a case, newest first. `children` come before it. */
export function ReviewHistory({ caseKey, children }: { caseKey: string; children?: ReactNode }) {
  const project = useProject();
  const reviews = useQuery(reviewsQuery(project, caseKey));
  return (
    <section className="case-section" aria-labelledby="reviews">
      <h2 id="reviews">Review history</h2>
      {children}
      {reviews.isPending && <Loading label="Loading the reviews" />}
      {reviews.isError && !reviews.data && (
        <LoadError error={reviews.error} onRetry={() => void reviews.refetch()} />
      )}
      {reviews.data?.length === 0 && <p className="muted">No reviews yet</p>}
      {reviews.data && reviews.data.length > 0 && (
        <ol className="reviews">
          {reviews.data.map((review) => {
            const [did, rest] = DID[review.action];
            return (
              <li key={review.id} className="card">
                <p>
                  <strong>{review.created_by}</strong> {did}{" "}
                  <Link to={`/p/${project.slug}/cases/${caseKey}/versions/${review.version}`}>
                    version {review.version}
                  </Link>
                  {rest && ` ${rest}`}
                  {review.action === "approved" && review.by_author && ". Approved by its author"}
                </p>
                <p className="hint">{formatDateTime(review.created_at)}</p>
                {review.comment && <p className="plain-text">{review.comment}</p>}
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
