export const ROLES = ["viewer", "qa_engineer", "qa_lead", "admin"] as const;
export type Role = (typeof ROLES)[number];

export const ROLE_LABELS: Record<Role, string> = {
  viewer: "Viewer",
  qa_engineer: "QA engineer",
  qa_lead: "QA lead",
  admin: "Admin",
};

/**
 * What each role can do today, for members and for API tokens alike. Keep this
 * in step with the roles that services pass to `open_project`.
 */
export const ROLE_ABILITIES: Record<Role, string> = {
  viewer: "Can see the project and its members. Cannot change anything.",
  qa_engineer: "For now the same as Viewer: can see the project and its members.",
  qa_lead: "For now the same as Viewer: can see the project and its members.",
  admin: "Can see the project, add and remove members, change roles, and create and revoke API tokens.",
};

/** For showing and hiding controls only. The server makes the real decision. */
export const hasRole = (role: Role, needed: Role) => ROLES.indexOf(role) >= ROLES.indexOf(needed);
