import type { Feature } from "../../app/feature";
import { MembersPage } from "./MembersPage";

export default {
  projectRoutes: [{ path: "members", element: <MembersPage /> }],
  projectNav: [{ label: "Members", to: "members", order: 100 }],
} satisfies Feature;
