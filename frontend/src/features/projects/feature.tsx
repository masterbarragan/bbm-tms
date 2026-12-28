import type { Feature } from "../../app/feature";
import { ProjectsPage } from "./ProjectsPage";

export default {
  globalRoutes: [{ path: "projects", element: <ProjectsPage /> }],
  globalNav: [{ label: "Projects", to: "/projects", order: 10 }],
} satisfies Feature;
