import type { Feature } from "../../app/feature";
import { TagsPage } from "./TagsPage";

export default {
  projectRoutes: [{ path: "tags", element: <TagsPage /> }],
  projectNav: [{ label: "Tags", to: "tags", order: 20 }],
} satisfies Feature;
