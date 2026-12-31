import { Link } from "react-router";
import { useProject } from "../../lib/projects";
import { taggedCases } from "./api";

/** The tags of a case. `linked`: each leads to all cases that have it. */
export function TagList({ tags, linked = false }: { tags: string[]; linked?: boolean }) {
  const project = useProject();
  return (
    <ul className="tags">
      {tags.map((tag) => (
        <li key={tag} className="tag">
          {linked ? <Link to={taggedCases(project, tag)}>{tag}</Link> : tag}
        </li>
      ))}
    </ul>
  );
}
