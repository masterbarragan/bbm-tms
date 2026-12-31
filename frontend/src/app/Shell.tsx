import { useEffect, useLayoutEffect, useRef } from "react";
import {
  NavLink,
  Navigate,
  Outlet,
  useLocation,
  useNavigationType,
  useParams,
} from "react-router";
import { ProjectSwitcher } from "./ProjectSwitcher";
import { globalNav, projectBar, projectNav } from "./registry";
import { NotFound } from "../components/NotFound";
import { LoadError, Loading } from "../components/states";
import { leavePage } from "../lib/leaveGuard";
import { clearPageNotice, setNotice, useNotice } from "../lib/notice";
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

/**
 * Another page starts at its top, without the message about the page before.
 * Back and Forward ("POP") are left to the browser, which returns to the old place.
 */
function useFreshPages() {
  const location = useLocation();
  const type = useNavigationType();
  const last = useRef(location);
  // Before painting, or it flickers: a page with its data in the cache is as
  // long as the one before at once, and would keep the scroll position.
  useLayoutEffect(() => {
    const { pathname, hash } = last.current;
    last.current = location;
    // A link within the page, such as "Skip to content".
    if (location.pathname === pathname && location.hash !== hash) return;
    clearPageNotice();
    // Filters that replace the address leave the reader where they are.
    const isSamePage = type === "REPLACE" && location.pathname === pathname;
    if (type !== "POP" && !isSamePage) window.scrollTo(0, 0);
  }, [location, type]);
}

/** The frame around every signed-in page. */
function Frame({ user }: { user: User }) {
  useFreshPages();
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
        {project && projectBar.map((Item, index) => <Item key={index} project={project} />)}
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
                <NavLink to={`/p/${project.slug}/${item.to}`}>
                  {item.label}
                  {item.Badge && <item.Badge project={project} />}
                </NavLink>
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
