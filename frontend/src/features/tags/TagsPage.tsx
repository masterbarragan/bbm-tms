import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { Link } from "react-router";
import { ConfirmDialog, Dialog } from "../../components/Dialog";
import { TextField } from "../../components/Field";
import { Form } from "../../components/Form";
import { Page } from "../../components/Page";
import { Empty, FormError, LoadError, Loading } from "../../components/states";
import { ApiError, request } from "../../lib/api";
import { keepFocusInPage } from "../../lib/focus";
import { setPageNotice } from "../../lib/notice";
import { projectKey, useProject } from "../../lib/projects";
import { hasRole } from "../../lib/roles";
import { useUpdateList } from "../../lib/useUpdateList";
import { TAG_LENGTH, taggedCases, tagsQuery, tagsUrl, type Tag } from "./api";

type Open = { action: "new" } | { action: "rename" | "delete"; tag: Tag } | null;

export function TagsPage() {
  const project = useProject();
  const tags = useQuery(tagsQuery(project));
  const [open, setOpen] = useState<Open>(null);
  const mayCreate = hasRole(project.role, "qa_engineer");
  const mayManage = hasRole(project.role, "qa_lead");
  const close = () => {
    setOpen(null);
    keepFocusInPage();
  };
  return (
    <Page
      title="Tags"
      actions={
        mayCreate && (
          <button type="button" className="button primary" onClick={() => setOpen({ action: "new" })}>
            New tag
          </button>
        )
      }
    >
      <p className="lead">
        Open a tag to see its test cases. The numbers include archived test cases.
        {mayCreate && !mayManage && " QA leads can rename and delete tags."}
      </p>
      {tags.isPending && <Loading label="Loading tags" />}
      {tags.isError && !tags.data && (
        <LoadError error={tags.error} onRetry={() => void tags.refetch()} />
      )}
      {tags.data?.length === 0 && (
        <Empty title="No tags yet">
          <p>
            Tags group test cases that belong together, such as smoke or payments, so that you can
            find them with one filter.{" "}
            {mayCreate
              ? "Create one here, or type it while you write a test case."
              : "QA engineers of this project can add them."}
          </p>
        </Empty>
      )}
      {tags.data && tags.data.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Tag</th>
                <th scope="col">Test cases</th>
                {mayManage && (
                  <th scope="col">
                    <span className="visually-hidden">Actions</span>
                  </th>
                )}
              </tr>
            </thead>
            <tbody>
              {tags.data.map((tag) => (
                <tr key={tag.id}>
                  <td className="tag-name">
                    <Link to={taggedCases(project, tag.name)}>{tag.name}</Link>
                  </td>
                  <td>{tag.case_count.toLocaleString("en")}</td>
                  {mayManage && (
                    <td className="row-actions">
                      <button
                        type="button"
                        className="button subtle"
                        aria-label={`Rename ${tag.name}`}
                        onClick={() => setOpen({ action: "rename", tag })}
                      >
                        Rename
                      </button>
                      <button
                        type="button"
                        className="button subtle"
                        aria-label={`Delete ${tag.name}`}
                        onClick={() => setOpen({ action: "delete", tag })}
                      >
                        Delete
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {open?.action === "new" && <NameDialog onClose={close} />}
      {open?.action === "rename" && <NameDialog tag={open.tag} onClose={close} />}
      {open?.action === "delete" && <DeleteDialog tag={open.tag} onClose={close} />}
    </Page>
  );
}

/** Shows the change in the list, and loads everything again that can show a tag. */
function useUpdateTags() {
  const project = useProject();
  const queryClient = useQueryClient();
  const updateList = useUpdateList();
  return (update: (tags: Tag[]) => Tag[]) => {
    updateList<Tag>(tagsQuery(project).queryKey, update);
    for (const name of ["case-list", "case"]) {
      void queryClient.invalidateQueries({ queryKey: projectKey(project, name) });
    }
  };
}

/** In the order of the server. */
const sorted = (tags: Tag[]) => tags.sort((a, b) => (a.name < b.name ? -1 : 1));

const cases = (count: number) => `${count.toLocaleString("en")} ${count === 1 ? "case" : "cases"}`;

function NameDialog({ tag, onClose }: { tag?: Tag; onClose: () => void }) {
  const project = useProject();
  const updateTags = useUpdateTags();
  const save = useMutation({
    mutationFn: (name: string) =>
      request<Tag>(tagsUrl(project, tag?.id), { method: tag ? "PATCH" : "POST", body: { name } }),
    onSuccess: (saved) => {
      updateTags((tags) => sorted([...tags.filter((item) => item.id !== saved.id), saved]));
      onClose();
      if (!tag) setPageNotice(`${saved.name} was created.`);
      else if (tag.name !== saved.name) setPageNotice(`${tag.name} is now ${saved.name}.`);
    },
  });
  return (
    <Dialog title={tag ? `Rename ${tag.name}` : "New tag"} onClose={onClose}>
      <Form onSubmit={(data) => save.mutateAsync(String(data.get("name")))}>
        <TextField
          label="Name"
          name="name"
          hint={
            tag && tag.case_count > 0
              ? `${cases(tag.case_count)} will show the new name. It is stored in small letters.`
              : "Such as smoke. It is stored in small letters and cannot contain a comma."
          }
          defaultValue={tag?.name}
          data-limit={TAG_LENGTH}
          pattern="[^,]*"
          data-format="A tag cannot contain a comma."
          autoComplete="off"
          autoCapitalize="none"
          error={save.error}
          required
        />
        <FormError error={save.error} fields={["name"]} />
        <div className="actions">
          <button type="button" className="button" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="button primary" aria-disabled={save.isPending}>
            {tag ? "Rename" : "Create tag"}
          </button>
        </div>
      </Form>
    </Dialog>
  );
}

const isInUse = (error: unknown) => error instanceof ApiError && error.status === 409;

function DeleteDialog({ tag, onClose }: { tag: Tag; onClose: () => void }) {
  const project = useProject();
  const updateTags = useUpdateTags();
  const refusedAt = useRef(-Infinity);
  const remove = useMutation({
    onError: () => {
      refusedAt.current = performance.now();
    },
    mutationFn: (fromCases: boolean) =>
      request(`${tagsUrl(project, tag.id)}${fromCases ? "?remove_from_cases=true" : ""}`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      updateTags((tags) => tags.filter((item) => item.id !== tag.id));
      onClose();
      setPageNotice(`${tag.name} was deleted.`);
    },
  });
  // The list can say that nobody uses it when by now somebody does.
  const inUse = tag.case_count > 0 || isInUse(remove.error);
  return (
    <ConfirmDialog
      title={`Delete ${tag.name}?`}
      action={inUse ? "Delete and remove from cases" : "Delete tag"}
      pending={remove.isPending}
      error={<FormError error={remove.error} />}
      onConfirm={() => {
        // The second click of a double click must not confirm what nobody has read yet.
        if (performance.now() - refusedAt.current < 500) return;
        return remove.mutateAsync(inUse);
      }}
      onClose={onClose}
    >
      {tag.case_count > 0 && (
        <p>
          <strong>{cases(tag.case_count)} {tag.case_count === 1 ? "has" : "have"} this tag.</strong>
        </p>
      )}
      <p>
        {inUse
          ? "It disappears from all of them, archived ones included. No test case is deleted."
          : "No test case has it. This cannot be undone."}
      </p>
    </ConfirmDialog>
  );
}
