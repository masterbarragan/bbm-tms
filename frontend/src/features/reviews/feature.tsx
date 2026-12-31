import type { Feature } from "../../app/feature";
import { ComparePage } from "./ComparePage";
import { QueuePage, WaitingCount } from "./QueuePage";
import { ReviewPage } from "./ReviewPage";

export default {
  projectRoutes: [
    { path: "reviews", element: <QueuePage /> },
    { path: "reviews/:caseKey", element: <ReviewPage /> },
    { path: "cases/:caseKey/compare", element: <ComparePage /> },
  ],
  projectNav: [{ label: "Reviews", to: "reviews", order: 12, Badge: WaitingCount }],
} satisfies Feature;
