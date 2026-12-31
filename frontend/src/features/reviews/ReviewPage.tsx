import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router";
import { Page } from "../../components/Page";
import { Loading } from "../../components/states";
import { formatDateTime } from "../../lib/formats";
import { useProject } from "../../lib/projects";
import { hasRole } from "../../lib/roles";
import {
  PRIORITY_LABELS,
  caseQuery,
  isDeleted,
  versionQuery,
  versionsQuery,
  type TestCase,
} from "../cases/api";
import { CaseLoadError } from "../cases/CaseContent";
import { reviewsQuery, useQueue, type Review } from "./api";
import { Changes, type Source } from "./Changes";
import { FeedbackForm } from "./FeedbackForm";
import { LastDecision } from "./LastDecision";
import { ReviewHistory } from "./ReviewHistory";
import { ReviewState } from "./ReviewState";
import { whyClosed } from "./whyClosed";
import { useFeedback, type Read } from "./useFeedback";
import { WriteAbout } from "./WriteAbout";

export function ReviewPage() {
  const { caseKey = "" } = useParams();
  // "Next" leads to the same page with another case, which starts afresh.
  return <OpenReview key={caseKey.toUpperCase()} caseKey={caseKey} />;
}

function OpenReview({ caseKey }: { caseKey: string }) {
  const project = useProject();
  const found = useQuery(caseQuery(project, caseKey));
  // What was loaded earlier may be out of date, and the reader would soon hear of a change
  // that was there before.
  const [isOpen, setIsOpen] = useState(false);
  if (!isOpen && found.data && !found.isFetching) setIsOpen(true);
  const isGone = isDeleted(found.error);
  // It stays when the case is deleted, because the reader may have typed something.
  if (isOpen && found.data) return <ReviewView item={found.data} isGone={isGone} />;
  if (found.isPending || (found.data && !isGone)) return <Loading label="Loading the review" />;
  return <CaseLoadError error={found.error} onRetry={() => void found.refetch()} />;
}

function ReviewView({ item, isGone }: { item: TestCase; isGone: boolean }) {
  const project = useProject();
  const { review } = item;
  const isWaiting = review.status === "pending" && !item.is_archived && !isGone;
  // `read` never changes under the eyes of the reader.
  const feedback = useFeedback(item, { follows: false });
  const { read, isReadOther, isReadOld } = feedback;
  // The review compares with it. Nobody should decide before that is on screen.
  const approved = useQuery({
    ...versionQuery(project, item.key, String(review.approved_version), read.created_at),
    enabled: isWaiting && review.approved_version !== null,
  });
  const isShown = review.approved_version === null || approved.data !== undefined;
  const next = useNextWaiting(item);
  const reviews = useQuery(reviewsQuery(project, item.key));
  const submission = reviews.data?.find(({ action }) => action === "submitted");
  const [decided, setDecided] = useState<Review | null>(null);
  const last = reviews.data?.find(({ action }) => action !== "commented");
  /** The reader ended this review a moment ago, and nothing happened since. */
  const did =
    decided && decided.id === (last ?? decided).id && decided.version === item.version
      ? DECIDED[decided.action]
      : undefined;

  const outcome = useRef<HTMLHeadingElement>(null);
  const wasWaiting = useRef(isWaiting);
  useEffect(() => {
    // The decision buttons are gone, maybe with the focus. Do not interrupt typing, though.
    if (wasWaiting.current && !isWaiting && !(document.activeElement instanceof HTMLTextAreaElement)) {
      outcome.current?.focus({ preventScroll: true });
      outcome.current?.scrollIntoView({ block: "center" });
    }
    wasWaiting.current = isWaiting;
  }, [isWaiting]);

  const mayDecide = hasRole(project.role, "qa_lead");
  const note = !isWaiting
    ? `${item.key} is not waiting for review, so you can only comment.${feedback.isAboutOld ? ` It is now at version ${item.version}, and your comment is about version ${read.version}, as you read it.` : ""}`
    : isReadOld
      ? "The test case changed. Look at what changed above before you decide."
      : !isShown &&
        (approved.isError
          ? "What changed could not be loaded. You can decide once it is on screen."
          : "You can decide as soon as the changes are on screen.");
  const nextLink = (kind: string) =>
    next.item && (
      <Link className={`button ${kind}`} to={`/p/${project.slug}/reviews/${next.item.key}`}>
        Next: {next.item.key}
      </Link>
    );
  return (
    <Page title={`Review ${item.key} ${item.title}`} actions={isWaiting && nextLink("")}>
      <p className="back">
        <Link to={`/p/${project.slug}/reviews`}>Review queue</Link>
      </p>
      {!isWaiting && (
        <section className="card outcome" aria-labelledby="outcome">
          <h2 id="outcome" ref={outcome} tabIndex={-1}>
            {isGone
              ? `${item.key} was deleted`
              : item.is_archived
                ? `${item.key} is archived, so nobody can review it`
                : did
                  ? `You ${did} version ${item.version}`
                  : `${item.key} is not waiting for review`}
          </h2>
          {!isGone && <ReviewState review={review} />}
          {!isGone && <LastDecision item={item} />}
          {!next.item && next.isLoaded && <p>Nothing else is waiting for review.</p>}
          <div className="page-actions">
            {nextLink("primary")}
            {!isGone && (
              <Link className="button" to={`/p/${project.slug}/cases/${item.key}`}>
                Open the test case
              </Link>
            )}
          </div>
        </section>
      )}
      {isWaiting && (
        <dl className="facts">
          <div>
            <dt>Version</dt>
            <dd>{read.version}</dd>
          </div>
          <div>
            <dt>Priority</dt>
            <dd>{PRIORITY_LABELS[item.priority]}</dd>
          </div>
          <div>
            <dt>Last approved</dt>
            <dd>{review.approved_version === null ? "Never" : `Version ${review.approved_version}`}</dd>
          </div>
          {review.submitted_at && (
            <div>
              <dt>Submitted</dt>
              <dd>
                {formatDateTime(review.submitted_at)} by {review.submitted_by}
              </dd>
            </div>
          )}
          {submission?.comment && (
            <div>
              <dt>Comment</dt>
              <dd className="plain-text">{submission.comment}</dd>
            </div>
          )}
        </dl>
      )}
      {isWaiting && isReadOld && (
        <Outdated item={item} read={read} isOther={isReadOther} onRead={feedback.readCurrent} />
      )}
      {isWaiting && !isReadOld && (
        <div className="changes">
          {review.approved_version === null && (
            <p>No version was approved yet, so this is the whole test case.</p>
          )}
          <Changes
            caseKey={item.key}
            createdAt={read.created_at}
            from={review.approved_version}
            to={contentOf(read)}
          />
        </div>
      )}
      <div className="case-section">
        {isWaiting && !mayDecide && (
          <p>Only a QA lead or admin can approve this version or ask for changes.</p>
        )}
        <FeedbackForm
          feedback={feedback}
          decision={!isWaiting || isReadOld ? "no" : isShown ? "yes" : "later"}
          note={mayDecide && note}
          closed={whyClosed(item, isGone, feedback.isAboutOther)}
          onSaved={(made) => made.action !== "commented" && setDecided(made)}
        />
        {/* While it waits, the new text comes on screen first. */}
        {!isGone && !(isWaiting && isReadOld) && <WriteAbout item={item} feedback={feedback} />}
      </div>
      <ReviewHistory caseKey={item.key} />
    </Page>
  );
}

const DECIDED: Partial<Record<Review["action"], string>> = {
  approved: "approved",
  changes_requested: "asked for changes to",
};

/** The text that was read, or its number if only that is known after signing in again. */
const contentOf = (read: Read): Source =>
  read.title !== undefined && read.preconditions !== undefined && read.steps !== undefined
    ? (read as TestCase)
    : read.version;

/** Someone edited the case while it was being read. A decision has to be about the new version. */
function Outdated(props: { item: TestCase; read: Read; isOther: boolean; onRead: () => void }) {
  const { item, read, isOther, onRead } = props;
  const project = useProject();
  const heading = useRef<HTMLHeadingElement>(null);
  const versions = useQuery(versionsQuery(project, item.key));
  const author = versions.data?.find(({ version }) => version === item.version)?.created_by;
  useEffect(() => {
    if (document.activeElement instanceof HTMLTextAreaElement) return;
    heading.current?.focus({ preventScroll: true });
    heading.current?.scrollIntoView({ block: "start" });
  }, [item.version]);
  return (
    <section className="card conflict outdated" aria-labelledby="outdated">
      <h2 id="outdated" ref={heading} tabIndex={-1}>
        {isOther
          ? `${item.key} was deleted after you opened it, and is now another test case`
          : `${author ?? "Someone"} changed this test case after you opened it`}
      </h2>
      <p role="status">
        {isOther
          ? "Nothing was decided. Read the new one before you decide."
          : `You read version ${read.version}, and it is now at version ${item.version}. Nothing was decided. Look at what changed first.`}
      </p>
      {!isOther && (
        <div className="changes">
          <Changes
            caseKey={item.key}
            createdAt={item.created_at}
            from={contentOf(read)}
            to={item}
          />
        </div>
      )}
      <div className="page-actions">
        <button
          type="button"
          className="button primary"
          onClick={() => {
            onRead();
            window.scrollTo(0, 0);
            document.getElementById("main")?.focus({ preventScroll: true });
          }}
        >
          {isOther ? "Review the new test case" : `Go on with version ${item.version}`}
        </button>
      </div>
    </section>
  );
}

/** The case that waits longest after this one, or else the first one in the queue. */
function useNextWaiting({ key, review }: TestCase) {
  const { list, items } = useQueue(useProject());
  // Its place in the queue is remembered when it has left it.
  const [since, setSince] = useState(review.submitted_at);
  if (review.submitted_at && review.submitted_at !== since) setSince(review.submitted_at);
  const others = items.filter((item) => item.key !== key);
  const place = items.findIndex((item) => item.key === key);
  const later =
    place >= 0 ? items[place + 1] : others.find((item) => since !== null && item.submitted_at > since);
  // It may be on a page of the list that is not loaded yet.
  const { hasNextPage, isFetching, isFetchNextPageError, fetchNextPage } = list;
  const isMissing = !later && since !== null && hasNextPage;
  useEffect(() => {
    if (isMissing && !isFetching && !isFetchNextPageError) void fetchNextPage();
  }, [isMissing, isFetching, isFetchNextPageError, fetchNextPage]);
  return { item: later ?? others[0], isLoaded: list.isSuccess };
}
