import type { Feature } from "../../app/feature";
import { EditSharedStepPage, NewSharedStepPage } from "./EditorPage";
import { LibraryPage } from "./LibraryPage";
import { SharedStepPage } from "./SharedStepPage";

export default {
  projectRoutes: [
    { path: "shared-steps", element: <LibraryPage /> },
    { path: "shared-steps/new", element: <NewSharedStepPage /> },
    { path: "shared-steps/:sharedId", element: <SharedStepPage /> },
    { path: "shared-steps/:sharedId/edit", element: <EditSharedStepPage /> },
  ],
  projectNav: [{ label: "Shared steps", to: "shared-steps", order: 15 }],
} satisfies Feature;
