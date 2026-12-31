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
  viewer: "Can see the project, its members, test cases, shared steps and tags. Cannot change anything.",
  qa_engineer: "Can see everything in the project, create, edit, archive and restore test cases and shared steps, and tag test cases, also with new tags.",
  qa_lead:
    "The same as QA engineer. Can also rename tags. A person, but not an API token, can also delete tags, a test case that is still at version 1, and a shared step that no test case ever used.",
  admin:
    "The same as QA lead. Can also add and remove members, change roles, and create and revoke API tokens.",
};

/** For showing and hiding controls only. The server makes the real decision. */
export const hasRole = (role: Role, needed: Role) => ROLES.indexOf(role) >= ROLES.indexOf(needed);
