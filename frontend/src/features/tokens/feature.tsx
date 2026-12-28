import type { Feature } from "../../app/feature";
import { TokensPage } from "./TokensPage";

export default {
  projectRoutes: [{ path: "tokens", element: <TokensPage /> }],
  projectNav: [{ label: "API tokens", to: "tokens", order: 110, role: "admin" }],
} satisfies Feature;
