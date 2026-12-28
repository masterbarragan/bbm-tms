import type { Feature } from "../../app/feature";
import { LoginPage } from "./LoginPage";

export default {
  publicRoutes: [{ path: "login", element: <LoginPage /> }],
} satisfies Feature;
