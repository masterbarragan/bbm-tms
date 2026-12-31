import { useMutation } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { flushSync } from "react-dom";
import { Link } from "react-router";
import { Dialog } from "../../components/Dialog";
import { TextAreaField } from "../../components/Field";
import { Form } from "../../components/Form";
import { FormError } from "../../components/states";
import { ApiError, request } from "../../lib/api";
import { readDraft, removeDraft, useKeepDraft } from "../../lib/draft";
import { useProject } from "../../lib/projects";
import { hasRole } from "../../lib/roles";
import { useSession } from "../../lib/session";
import { keepFocusInPage } from "../../lib/focus";
import { useBusy } from "../../lib/useBusy";
import { casesUrl, type TestCase } from "../cases/api";
import { COMMENT_LENGTH, useUpdateReviews } from "./api";
import { LastDecision } from "./LastDecision";
import { ReviewState } from "./ReviewState";

interface Comment extends Pick<TestCase, "created_at"> {
  text: string;
}

/** On the page of a case: where its review stands, and submitting it or taking it back. */
export function ReviewCard({ item, isGone }: { item: TestCase; isGone: boolean }) {
  const project = useProject();
  const { status } = item.review;
  const update = useUpdateReviews();
  const run = useBusy();
  const [userId] = useState(useSession()?.user.id ?? 0);
  const place = `${project.id}.submit-review.${item.key}`;
  // Here and not in the dialog, so that it is still there after closing that.
  // It belongs to the case it was written for, and not to a new one with the same key.
  const [comment, setComment] = useState(() => readDraft<Comment>(userId, place));
  useKeepDraft(userId, place, comment?.text.trim() ? comment : null);
  /** The case as the user saw it when the dialog opened. */
  const [submitting, setSubmitting] = useState<TestCase | null>(null);
  /**
   * It says what happened. "Submit" and "Withdraw" take the place of each other, so with the
   * focus left there a second Enter would undo the first.
   */
  const outcome = useRef<HTMLDivElement>(null);
  const withdraw = useMutation({
    mutationFn: () =>
      request<TestCase>(`${casesUrl(project, item.key)}/withdraw-review`, {
        method: "POST",
        body: { case_created_at: item.created_at },
      }),
    onSuccess: (saved) => {
      outcome.current?.focus();
      update.moved(saved);
    },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409) update.reload(item.key);
    },
  });
  const isWaiting = status === "pending" && !item.is_archived;
  const mayMove = hasRole(project.role, "qa_engineer") && !item.is_archived && status !== "approved";
  // The dialog stays, because there may be text in it to copy.
  if (isGone && !submitting) return null;
  return (
    <section className="card review-card" aria-labelledby="review">
      <h2 id="review">Review</h2>
      <div role="status" ref={outcome} tabIndex={-1}>
        <ReviewState review={item.review} />
      </div>
      {status === "changes_requested" && <LastDecision item={item} />}
      <FormError error={withdraw.error} />
      {(mayMove || isWaiting) && (
        <div className="page-actions">
          {isWaiting && (
            <Link className="button" to={`/p/${project.slug}/reviews/${item.key}`}>
              Open the review
            </Link>
          )}
          {mayMove && (
            <button
              key="move"
              type="button"
              className="button"
              aria-disabled={withdraw.isPending}
              onClick={(event) => {
                // Withdraw turns into Submit under the pointer, so the second click of a
                // double click would start the opposite.
                if (event.detail >= 2) return;
                if (isWaiting) {
                  run(() => withdraw.mutateAsync());
                } else {
                  withdraw.reset();
                  setSubmitting(item);
                }
              }}
            >
              {isWaiting ? "Withdraw" : "Submit for review"}
            </button>
          )}
        </div>
      )}
      {submitting && (
        <SubmitDialog
          item={item}
          isGone={isGone}
          read={submitting}
          onRead={() => setSubmitting(item)}
          comment={comment?.created_at === submitting.created_at ? comment.text : ""}
          onComment={(text) => setComment({ text, created_at: submitting.created_at })}
          onSubmitted={(saved) => {
            setComment(null);
            removeDraft(userId, place);
            // Closing gives the focus back to the button that opened it.
            flushSync(() => setSubmitting(null));
            outcome.current?.focus();
            update.moved(saved);
          }}
          onClose={() => {
            setSubmitting(null);
            // The button that opened it may be gone.
            if (isGone) keepFocusInPage();
          }}
        />
      )}
    </section>
  );
}

function SubmitDialog(props: {
  /** The case as it is now. */
  item: TestCase;
  isGone: boolean;
  /** The case as the user has seen it. */
  read: TestCase;
  onRead: () => void;
  comment: string;
  onComment: (comment: string) => void;
  onSubmitted: (saved: TestCase) => void;
  onClose: () => void;
}) {
  const { item, isGone, read, onRead, comment, onComment, onSubmitted, onClose } = props;
  const project = useProject();
  const update = useUpdateReviews();
  const submit = useMutation({
    mutationFn: () =>
      request<TestCase>(`${casesUrl(project, item.key)}/submit-review`, {
        method: "POST",
        body: { version: read.version, comment, case_created_at: read.created_at },
      }),
    onSuccess: onSubmitted,
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409) update.reload(item.key);
    },
  });
  const wentOn = useRef(false);
  const about = useRef<HTMLDivElement>(null);
  const isOther = item.created_at !== read.created_at;
  const isOutdated = isOther || item.version !== read.version;
  return (
    <Dialog title={`Submit ${item.key} for review`} onClose={onClose}>
      <Form onSubmit={() => (isOutdated || isGone ? undefined : submit.mutateAsync())}>
        <div role="status" ref={about}>
          {isGone ? (
            <p>
              <strong>{item.key} was deleted.</strong> Nothing was submitted.
              {comment.trim() && " Your comment stays here for you to copy until you close this."}
            </p>
          ) : isOutdated ? (
            <>
              <p>
                <strong>
                  {isOther
                    ? `${item.key} was deleted, and is now another test case.`
                    : `${item.key} changed. It is now at version ${item.version}, and you have seen version ${read.version}.`}
                </strong>{" "}
                Nothing was submitted.
                {isOther &&
                  comment.trim() &&
                  " Copy your comment if you need it, because it does not go on with you."}
              </p>
              {!isOther && (
                <p>
                  <a
                    href={`/p/${project.slug}/cases/${item.key}/compare?from=${read.version}&to=${item.version}`}
                    target="_blank"
                    // The new tab gets a copy of the session, which it would not without this.
                    rel="opener"
                  >
                    See what changed (opens a new tab)
                  </a>
                </p>
              )}
            </>
          ) : (
            <p>
              Version {read.version} waits in the review queue until a QA lead or admin approves it
              or asks for changes.
            </p>
          )}
        </div>
        <TextAreaField
          label="Comment (optional)"
          name="comment"
          value={comment}
          rows={3}
          // The dialog closes when it is sent, and later text would go with it.
          readOnly={submit.isPending || isGone}
          data-limit={COMMENT_LENGTH}
          hint="What is new, or what to look at"
          onChange={(event) => onComment(event.target.value)}
          error={submit.error}
        />
        {!isOutdated && !isGone && <FormError error={submit.error} fields={["comment"]} />}
        <div className="actions">
          {!isGone && (
            <button type="button" className="button" onClick={onClose}>
              Cancel
            </button>
          )}
          {/* One button, so the focus is not lost when its meaning changes. */}
          <button
            type={isOutdated || isGone ? "button" : "submit"}
            className="button primary"
            aria-disabled={submit.isPending}
            onClick={(event) => {
              if (isGone) {
                onClose();
                return;
              }
              const isSecondClick = wentOn.current && event.detail >= 2;
              wentOn.current = isOutdated;
              if (!isOutdated) {
                // A double click on "Go on" would submit what nobody has read yet.
                if (isSecondClick) event.preventDefault();
                return;
              }
              // The button turns into Submit before the browser is done with this click.
              event.preventDefault();
              submit.reset();
              onRead();
              // A second Enter would submit it too. It takes the focus only from here on:
              // the browser opens a dialog on the first thing that can, which is the comment.
              if (about.current) about.current.tabIndex = -1;
              about.current?.focus();
            }}
          >
            {isGone
              ? "Close"
              : isOutdated
                ? `Go on with version ${item.version}`
                : "Submit for review"}
          </button>
        </div>
      </Form>
    </Dialog>
  );
}
