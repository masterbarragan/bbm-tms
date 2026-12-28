import { useEffect, useRef } from "react";
import { NavLink, Navigate, Outlet, useLocation, useParams } from "react-router";
import { ProjectSwitcher } from "./ProjectSwitcher";
import { globalNav, projectNav } from "./registry";
import { NotFound } from "../components/NotFound";
import { LoadError, Loading } from "../components/states";
import { leavePage } from "../lib/leaveGuard";
import { setNotice, useNotice } from "../lib/notice";
import { rememberProject, useProjects } from "../lib/projects";
import { hasRole } from "../lib/roles";
import { clearSession, getEndReason, useSession, type User } from "../lib/session";

/** Lets signed-in users through. It loads nothing, so signing out loads nothing either. */
export function Shell() {
  const session = useSession();
  const location = useLocation();
  if (session) return <Frame user={session.user} />;
  // After an expired session, sign-in leads back to the same page.
  const from = getEndReason() === "signed-out" ? undefined : location.pathname + location.search;
  return <Navigate to="/login" replace state={{ from }} />;
}

/** The live region is always there, because one added with its text may go unread. */
function Notice({ projectSlug }: { projectSlug: string | undefined }) {
  const notice = useNotice();
  const seen = useRef({ notice, projectSlug });
  // A message about one project would be wrong on the pages of another.
  useEffect(() => {
    if (notice !== seen.current.notice) seen.current = { notice, projectSlug };
    else if (notice && projectSlug && projectSlug !== seen.current.projectSlug) setNotice(null);
  }, [notice, projectSlug]);
  return (
    <div role="status">
      {notice && (
        <div className="notice page-notice">
          <p>{notice}</p>
          <button type="button" className="button subtle" onClick={() => setNotice(null)}>
            Dismiss
          </button>
        </div>
      )}
    </div>
  );
}

/** The frame around every signed-in page. */
function Frame({ user }: { user: User }) {
  const { projectSlug } = useParams();
  const { data: projects } = useProjects();
  const project = projects?.find((item) => item.slug === projectSlug);
  const projectItems = project
    ? projectNav.filter((item) => !item.role || hasRole(project.role, item.role))
    : [];
  const globalItems = globalNav.filter((item) => !item.superadmin || user.is_superadmin);

  return (
    <div className="shell">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <header className="topbar">
        <NavLink to="/projects" className="brand">
          BBM TMS
        </NavLink>
        <ProjectSwitcher projects={projects ?? []} current={project} />
        <div className="account">
          <span>{user.name}</span>
          <button
            type="button"
            className="button subtle"
            onClick={() => leavePage(() => clearSession("signed-out"))}
          >
            Sign out
          </button>
        </div>
      </header>
      <nav className="sidebar" aria-label="Main">
        {project && (
          <ul aria-label={project.name}>
            {projectItems.map((item) => (
              <li key={item.to}>
                <NavLink to={`/p/${project.slug}/${item.to}`}>{item.label}</NavLink>
              </li>
            ))}
          </ul>
        )}
        <ul aria-label="All projects">
          {globalItems.map((item) => (
            <li key={item.to}>
              <NavLink to={item.to}>{item.label}</NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <main id="main" tabIndex={-1}>
        <Notice projectSlug={projectSlug} />
        <Outlet />
      </main>
    </div>
  );
}

/** Finds the project in the address and hands it to the page inside. */
export function ProjectLayout() {
  const { projectSlug } = useParams();
  const projects = useProjects();
  const project = projects.data?.find((item) => item.slug === projectSlug);
  const slug = project?.slug;
  useEffect(() => {
    if (slug) rememberProject(slug);
  }, [slug]);

  if (projects.isPending) return <Loading label="Loading the project" />;
  if (project) return <Outlet key={project.id} context={project} />;
  if (projects.isError) {
    return <LoadError error={projects.error} onRetry={() => void projects.refetch()} />;
  }
  return (
    <NotFound title="Project not found">
      <p>It does not exist, or you are not a member. A project admin can add you.</p>
    </NotFound>
  );
}
