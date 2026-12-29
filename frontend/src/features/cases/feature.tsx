import type { Feature } from "../../app/feature";
import { CasePage } from "./CasePage";
import { CasesPage } from "./CasesPage";
import { EditCasePage, NewCasePage } from "./EditorPage";
import { VersionPage } from "./VersionPage";

export default {
  projectRoutes: [
    { path: "cases", element: <CasesPage /> },
    { path: "cases/new", element: <NewCasePage /> },
    { path: "cases/:caseKey", element: <CasePage /> },
    { path: "cases/:caseKey/edit", element: <EditCasePage /> },
    { path: "cases/:caseKey/versions/:version", element: <VersionPage /> },
  ],
  projectNav: [{ label: "Test cases", to: "cases", order: 10 }],
} satisfies Feature;
