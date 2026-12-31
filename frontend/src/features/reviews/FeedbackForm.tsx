import { useMutation } from "@tanstack/react-query";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { flushSync } from "react-dom";
import { ConfirmLeave } from "../../components/ConfirmLeave";
import { TextAreaField } from "../../components/Field";
import { Form } from "../../components/Form";
import { FormError } from "../../components/states";
import { ApiError, request } from "../../lib/api";
import { useProject } from "../../lib/projects";
import { hasRole } from "../../lib/roles";
import { casesUrl } from "../cases/api";
import { COMMENT_LENGTH, useUpdateReviews, type Decision, type Review } from "./api";
import type { Feedback } from "./useFeedback";

interface Props {
  feedback: Feedback;
  /** `later`: the text to decide about is not on screen yet. */
  decision: "no" | "later" | "yes";
  /** Something to know before sending. */
  note?: ReactNode;
  /** Why nobody can comment. Text that was typed stays to copy. */
  closed?: string;
  onSaved?: (made: Review) => void;
}

/** A comment on a case, or a decision about it. What was typed stays until it is saved. */
export function FeedbackForm({ feedback, decision, note, closed, onSaved }: Props) {
  const project = useProject();
  const { text, setText, isTyped, about, forgetDraft } = feedback;
  const update = useUpdateReviews();
  const mayWrite = hasRole(project.role, "qa_engineer");
  const isLead = hasRole(project.role, "qa_lead");
  const [chosen, setChosen] = useState<Decision | null>(null);

  const send = useMutation({
    mutationFn: (sent: {
      decision: Decision;
      version: number;
      comment: string;
      case_created_at: string;
    }) =>
      request<Review>(`${casesUrl(project, about.key)}/reviews`, { method: "POST", body: sent }),
    onSuccess: (made, { comment }) => {
      // Not what was typed since.
      setText((now) => (now === comment ? "" : now));
      onSaved?.(made);
      update.reviewed(about.key, made);
    },
    onError: (error) => {
      // The case changed, or someone else decided. The page says what happened.
      if (error instanceof ApiError && error.status === 409) update.reload(about.key);
    },
  });
  // What was said about an earlier version or another case says nothing about this one.
  const isSentAbout =
    send.variables?.version === about.version &&
    send.variables.case_created_at === about.created_at;
  const error = isSentAbout ? send.error : null;
  const wasClosed = useRef(closed);
  useEffect(() => {
    // Commenting works again, so why it was refused is out of date.
    if (wasClosed.current && !closed && send.isError) send.reset();
    wasClosed.current = closed;
  }, [closed, send]);
  const isRefused = error instanceof ApiError && error.status === 403;
  const problem = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // The buttons go away with the role, and the message about it would be out of sight.
    if (isRefused) problem.current?.focus();
  }, [isRefused]);

  const mayComment = mayWrite && !closed;
  if (!mayComment && !isTyped && !isRefused) return null;
  const mayDecide = mayComment && isLead && decision !== "no";
  const button = (what: Decision, label: string, kind = "") => (
    <button
      type="submit"
      className={`button ${kind}`}
      disabled={what !== "comment" && decision === "later"}
      aria-disabled={send.isPending}
      onClick={() => {
        // The answer to the last one says nothing about this one.
        if (!send.isPending) send.reset();
        // Before the form checks its fields: an approval needs no comment.
        flushSync(() => setChosen(what));
      }}
    >
      {label}
    </button>
  );
  const status = () => {
    if (send.data && isTyped) return "Saved. What you typed after that was not sent.";
    if (closed) return `${closed} Your comment was not sent. It stays here for you to copy.`;
    if (!mayWrite && !isRefused) {
      return "Your role in this project does not allow comments any more. Your text stays here for you to copy.";
    }
    if (send.data?.action === "commented") return "Your comment was added.";
    if (feedback.wasMoved) return `You now write about version ${about.version}.`;
    return note;
  };
  return (
    <Form
      className="feedback"
      aria-label="Comment or decide"
      onSubmit={() => {
        if (!chosen || !mayComment) return;
        return send.mutateAsync({
          decision: chosen,
          version: about.version,
          comment: text,
          case_created_at: about.created_at,
        });
      }}
    >
      <TextAreaField
        label="Comment"
        name="comment"
        value={text}
        rows={3}
        readOnly={!mayComment}
        required={mayComment && chosen !== null && chosen !== "approve"}
        data-limit={COMMENT_LENGTH}
        hint={
          mayDecide
            ? `About version ${about.version}. Needed to ask for changes, and optional for an approval.`
            : `About version ${about.version}. It cannot be changed or deleted later.`
        }
        onChange={(event) => {
          setText(event.target.value);
          if (send.isSuccess) send.reset();
        }}
        error={error}
      />
      <div ref={problem} tabIndex={-1} className="feedback-problem">
        {isRefused ? (
          <p className="form-error" role="alert">
            Nothing was saved. Your role in this project does not allow it any more.
            {isTyped && " Your text is still here to copy."}
          </p>
        ) : (
          !closed && <FormError error={error} fields={["comment"]} />
        )}
      </div>
      {/* Always there, because a live region added with its text may go unread. */}
      <div
        role="status"
        // `WriteAbout` puts the focus here.
        tabIndex={-1}
        className={closed ? "feedback-status feedback-closed" : "feedback-status"}
      >
        {status()}
      </div>
      {mayComment && (
        <div className="form-actions">
          {mayDecide && button("approve", `Approve version ${about.version}`, "primary")}
          {mayDecide && button("request_changes", "Ask for changes")}
          {button("comment", "Add comment")}
        </div>
      )}
      {isTyped && (
        <ConfirmLeave title="Leave without sending?" onLeave={forgetDraft}>
          <p>Your comment is not saved, and is lost if you leave.</p>
        </ConfirmLeave>
      )}
    </Form>
  );
}
