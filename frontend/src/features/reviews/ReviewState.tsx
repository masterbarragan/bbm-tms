import { formatDateTime } from "../../lib/formats";
import type { CaseReview } from "../cases/api";

/** Where the review of a case stands, in words. */
export function ReviewState({ review }: { review: CaseReview }) {
  const { status, approved_version, approved_by, approved_at, submitted_by, submitted_at } = review;
  const approval = approved_at && (
    <>
      {formatDateTime(approved_at)}
      {review.approved_by_author && ". Approved by its author"}
    </>
  );
  if (status === "approved") {
    return (
      <p>
        <strong>
          Approved, version {approved_version}, by {approved_by}
        </strong>
        <br />
        {approval}
      </p>
    );
  }
  if (status === "none") {
    return approved_version === null ? (
      <p>
        <strong>Not reviewed</strong>
      </p>
    ) : (
      <p>
        <strong>Not approved. Version {approved_version} was approved.</strong>
        <br />
        By {approved_by}, {approval}
      </p>
    );
  }
  return (
    <p>
      <strong>{status === "pending" ? "Waiting for review" : "Changes requested"}</strong>
      <br />
      {submitted_at && `Submitted ${formatDateTime(submitted_at)} by ${submitted_by}. `}
      {approved_version === null
        ? "No version was approved yet."
        : `Version ${approved_version} was approved by ${approved_by}.`}
    </p>
  );
}
