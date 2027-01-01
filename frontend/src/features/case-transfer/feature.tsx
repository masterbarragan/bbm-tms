import type { Feature } from "../../app/feature";
import { ImportPage } from "./ImportPage";

export default {
  projectRoutes: [{ path: "cases/import", element: <ImportPage /> }],
} satisfies Feature;
