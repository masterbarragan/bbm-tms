import type { TestCase } from "../cases/api";
import { FeedbackForm } from "./FeedbackForm";
import type { Feedback } from "./useFeedback";
import { whyClosed } from "./whyClosed";
import { WriteAbout } from "./WriteAbout";

/** On the page of a case, which always shows the case as it is now. */
export function CommentOnCase(props: { item: TestCase; isGone: boolean; feedback: Feedback }) {
  const { item, isGone, feedback } = props;
  const { about, isAboutOther, isAboutOld } = feedback;
  return (
    <>
      <FeedbackForm
        feedback={feedback}
        decision="no"
        closed={whyClosed(item, isGone, isAboutOther)}
        note={
          isAboutOld &&
          `This test case changed while you were writing, and this page now shows version ${item.version}. Your comment is about version ${about.version}, as you read it.`
        }
      />
      {!isGone && <WriteAbout item={item} feedback={feedback} />}
    </>
  );
}
