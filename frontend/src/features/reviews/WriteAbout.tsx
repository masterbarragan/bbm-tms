import { flushSync } from "react-dom";
import { useProject } from "../../lib/projects";
import { hasRole } from "../../lib/roles";
import type { TestCase } from "../cases/api";
import type { Feedback } from "./useFeedback";

/** Moves a comment to the case as it is now, for its writer to choose. */
export function WriteAbout({ item, feedback }: { item: TestCase; feedback: Feedback }) {
  const project = useProject();
  const mayWrite = hasRole(project.role, "qa_engineer");
  if (!mayWrite || !feedback.isAboutOld || item.is_archived) return null;
  return (
    <button
      type="button"
      className="button"
      onClick={() => {
        flushSync(feedback.writeAboutCurrent);
        // This button is gone now, with the focus. The status says what happened, and a
        // second Enter does nothing there.
        document.querySelector<HTMLElement>(".feedback-status")?.focus();
      }}
    >
      {feedback.isAboutOther
        ? `Write about the new ${item.key} instead`
        : `Write about version ${item.version} instead`}
    </button>
  );
}
