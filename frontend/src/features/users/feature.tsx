import type { Feature } from "../../app/feature";
import { UsersPage } from "./UsersPage";

export default {
  globalRoutes: [{ path: "users", element: <UsersPage /> }],
  globalNav: [{ label: "Users", to: "/users", order: 20, superadmin: true }],
} satisfies Feature;
