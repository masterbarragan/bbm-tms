import { useLocation, useNavigate } from "react-router";
import type { Project } from "../lib/projects";

/** Switching keeps you in the same part of the other project, such as its list of cases. */
export function ProjectSwitcher(props: { projects: Project[]; current?: Project }) {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  if (props.projects.length === 0) return null;
  const page = props.current ? (pathname.split("/")[3] ?? "cases") : "cases";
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
