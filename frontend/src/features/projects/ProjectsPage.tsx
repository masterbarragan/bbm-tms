import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router";
import { Dialog } from "../../components/Dialog";
import { TextField } from "../../components/Field";
import { Form } from "../../components/Form";
import { Page } from "../../components/Page";
import { Empty, FormError, LoadError, Loading } from "../../components/states";
import { request } from "../../lib/api";
import { SLUG_FORMAT } from "../../lib/formats";
import { lastProject, projectsQuery, useProjects, type Project } from "../../lib/projects";
import { ROLE_LABELS } from "../../lib/roles";
import { useSession } from "../../lib/session";
import { useUpdateList } from "../../lib/useUpdateList";

export function ProjectsPage() {
  const projects = useProjects();
  const isSuperadmin = useSession()?.user.is_superadmin ?? false;
  const [creating, setCreating] = useState(false);
  const [search] = useSearchParams();

  if (search.get("open") === "last" && projects.data) {
    const last = projects.data.find((item) => item.slug === lastProject());
    const only = projects.data.length === 1 ? projects.data[0] : undefined;
    const target = last ?? only;
    return <Navigate to={target ? `/p/${target.slug}` : "/projects"} replace />;
  }

  return (
    <Page
      title="Projects"
      actions={
        isSuperadmin && (
          <button type="button" className="button primary" onClick={() => setCreating(true)}>
            New project
          </button>
        )
      }
    >
      {projects.isPending && <Loading label="Loading projects" />}
      {projects.isError && !projects.data && (
        <LoadError error={projects.error} onRetry={() => void projects.refetch()} />
      )}
      {projects.data?.length === 0 && (
        <Empty title="You are not in any project">
          <p>
            {isSuperadmin
              ? "Superadmins see only the projects they belong to. Ask a project's admin to add you, or create a new project."
              : "Ask a project admin to add you."}
          </p>
        </Empty>
      )}
      {projects.data && projects.data.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Slug</th>
                <th scope="col">Your role</th>
              </tr>
            </thead>
            <tbody>
              {projects.data.map((project) => (
                <tr key={project.id}>
                  <td>
                    <Link to={`/p/${project.slug}`}>{project.name}</Link>
                  </td>
                  <td>
                    <code>{project.slug}</code>
                  </td>
                  <td>{ROLE_LABELS[project.role]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {creating && <NewProjectDialog onClose={() => setCreating(false)} />}
    </Page>
  );
}

const toSlug = (name: string) =>
  name
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .slice(0, 50)
    .replace(/^-|-$/g, "");

function NewProjectDialog({ onClose }: { onClose: () => void }) {
  const [name, setName] = useState("");
  const [ownSlug, setOwnSlug] = useState<string | null>(null);
  const slug = ownSlug ?? toSlug(name);
  const updateList = useUpdateList();
  const navigate = useNavigate();
  const create = useMutation({
    mutationFn: () =>
      request<Project>("/api/v1/projects", { method: "POST", body: { name, slug } }),
    onSuccess: async (project) => {
      updateList<Project>(projectsQuery.queryKey, (projects) => [...projects, project]);
      await navigate(`/p/${project.slug}`);
    },
  });
  return (
    <Dialog title="New project" onClose={onClose}>
      <Form onSubmit={() => create.mutateAsync()}>
        <TextField
          label="Name"
          name="name"
          value={name}
          onChange={(event) => setName(event.target.value)}
          error={create.error}
          maxLength={100}
          required
        />
        <TextField
          label="Slug"
          name="slug"
          value={slug}
          onChange={(event) => setOwnSlug(event.target.value)}
          error={create.error}
          hint="Used in links. Small letters, numbers and hyphens. It cannot be changed later."
          {...SLUG_FORMAT}
          minLength={2}
          maxLength={50}
          required
        />
        <FormError error={create.error} fields={["name", "slug"]} />
        <div className="actions">
          <button type="button" className="button" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="button primary" disabled={create.isPending}>
            Create project
          </button>
        </div>
      </Form>
    </Dialog>
  );
}
