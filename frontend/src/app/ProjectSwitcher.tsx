import { useLocation, useNavigate } from "react-router";
import type { Project } from "../lib/projects";

/** Switching keeps you on the same kind of page in the other project. */
export function ProjectSwitcher(props: { projects: Project[]; current?: Project }) {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  if (props.projects.length === 0) return null;
  const page = props.current ? (pathname.split("/")[3] ?? "members") : "members";
  return (
    <label className="switcher">
      <span>Project</span>
      <select
        value={props.current?.slug ?? ""}
        onChange={(event) => void navigate(`/p/${event.target.value}/${page}`)}
      >
        {!props.current && (
          <option value="" disabled>
            Choose a project
          </option>
        )}
        {props.projects.map((project) => (
          <option key={project.id} value={project.slug}>
            {project.name}
          </option>
        ))}
      </select>
    </label>
  );
}
