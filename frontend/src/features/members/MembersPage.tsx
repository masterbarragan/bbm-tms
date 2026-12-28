import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { ConfirmDialog } from "../../components/Dialog";
import { TextField } from "../../components/Field";
import { Form } from "../../components/Form";
import { Page } from "../../components/Page";
import { RoleField, RoleGuide } from "../../components/Role";
import { Empty, FormError, LoadError, Loading, errorMessage } from "../../components/states";
import { request } from "../../lib/api";
import { keepFocusInPage } from "../../lib/focus";
import { setNotice } from "../../lib/notice";
import { projectKey, projectsQuery, useProject, type Project } from "../../lib/projects";
import { ROLES, ROLE_ABILITIES, ROLE_LABELS, hasRole, type Role } from "../../lib/roles";
import { useSession } from "../../lib/session";
import { useUpdateList } from "../../lib/useUpdateList";

interface Member {
  user_id: number;
  email: string;
  name: string;
  role: Role;
}

/** Shows a change to the members, and to the user's own access if it was about them. */
function useUpdateMembers() {
  const project = useProject();
  const ownId = useSession()?.user.id;
  const updateList = useUpdateList();
  const queryClient = useQueryClient();
  return {
    set(member: Member) {
      updateList<Member>(projectKey(project, "members"), (members) =>
        members.some((item) => item.user_id === member.user_id)
          ? members.map((item) => (item.user_id === member.user_id ? member : item))
          : [...members, member],
      );
      updateList<Project>(projectsQuery.queryKey, (projects) =>
        projects.map((item) =>
          item.id === project.id && member.user_id === ownId ? { ...item, role: member.role } : item,
        ),
      );
    },
    remove(userId: number) {
      updateList<Member>(projectKey(project, "members"), (members) =>
        members.filter((item) => item.user_id !== userId),
      );
    },
    /** After the user left. Call it once no page of the project is open. */
    leave() {
      queryClient.removeQueries({ queryKey: projectKey(project) });
      updateList<Project>(projectsQuery.queryKey, (projects) =>
        projects.filter((item) => item.id !== project.id),
      );
    },
    /** After a refusal: someone else may have changed the member meanwhile. */
    reload() {
      updateList(projectKey(project, "members"), (members) => members);
      updateList(projectsQuery.queryKey, (projects) => projects);
    },
  };
}

export function MembersPage() {
  const project = useProject();
  const isAdmin = hasRole(project.role, "admin");
  const [removing, setRemoving] = useState<Member | null>(null);
  const members = useQuery({
    queryKey: projectKey(project, "members"),
    queryFn: ({ signal }) => request<Member[]>(`/api/v1/projects/${project.id}/members`, { signal }),
  });

  return (
    <Page title="Members">
      {isAdmin && members.data && <AddMemberForm />}
      {members.isPending && <Loading label="Loading members" />}
      {members.isError && !members.data && (
        <LoadError error={members.error} onRetry={() => void members.refetch()} />
      )}
      {members.data?.length === 0 && <Empty title="No members" />}
      {members.data && members.data.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Email</th>
                <th scope="col">Role</th>
                {isAdmin && (
                  <th scope="col">
                    <span className="visually-hidden">Actions</span>
                  </th>
                )}
              </tr>
            </thead>
            <tbody>
              {members.data.map((member) => (
                <tr key={member.user_id}>
                  <td>{member.name}</td>
                  <td>{member.email}</td>
                  <td>{isAdmin ? <RoleSelect member={member} /> : ROLE_LABELS[member.role]}</td>
                  {isAdmin && (
                    <td className="row-actions">
                      <button
                        type="button"
                        className="button subtle"
                        aria-label={`Remove ${member.name}`}
                        onClick={() => setRemoving(member)}
                      >
                        Remove
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {removing && <RemoveDialog member={removing} onClose={() => setRemoving(null)} />}
    </Page>
  );
}

function AddMemberForm() {
  const project = useProject();
  const members = useUpdateMembers();
  const form = useRef<HTMLFormElement>(null);
  const add = useMutation({
    mutationFn: (body: { email: string; role: string }) =>
      request<Member>(`/api/v1/projects/${project.id}/members`, { method: "POST", body }),
    onSuccess: (member) => {
      form.current?.reset();
      members.set(member);
    },
  });
  return (
    <Form
      ref={form}
      className="card inline-form"
      aria-label="Add a member"
      onSubmit={(data) =>
        add.mutateAsync({ email: String(data.get("email")), role: String(data.get("role")) })
      }
    >
      <TextField label="Email" name="email" type="email" error={add.error} required />
      <RoleField defaultRole="qa_engineer" error={add.error} />
      <button type="submit" className="button primary" disabled={add.isPending}>
        Add member
      </button>
      <FormError error={add.error} fields={["email", "role"]} />
      <RoleGuide />
      <p className="visually-hidden" role="status">
        {add.isSuccess && `${add.data.name} was added.`}
      </p>
    </Form>
  );
}

/**
 * Choosing a role only prepares the change. Some browsers report a change for
 * every arrow key, so saving at once could hand out admin on the way past it.
 */
function RoleSelect({ member }: { member: Member }) {
  const project = useProject();
  const members = useUpdateMembers();
  const isSelf = useSession()?.user.id === member.user_id;
  const select = useRef<HTMLSelectElement>(null);
  const hintId = useId();
  const [draft, setDraft] = useState<Role | null>(null);
  const [confirming, setConfirming] = useState(false);
  const change = useMutation({
    mutationFn: (role: Role) =>
      request<Member>(`/api/v1/projects/${project.id}/members/${member.user_id}`, {
        method: "PATCH",
        body: { role },
      }),
    onSuccess: members.set,
    onError: members.reload,
    onSettled: () => {
      setDraft(null);
      setConfirming(false);
      keepFocusInPage(select.current);
    },
  });
  const changed = draft !== null && draft !== member.role;
  return (
    <Form
      className="role-form"
      onSubmit={() => {
        if (!changed) return;
        if (isSelf) setConfirming(true);
        else return change.mutateAsync(draft);
      }}
    >
      <select
        ref={select}
        aria-label={`Role of ${member.name}`}
        aria-describedby={changed ? hintId : undefined}
        value={draft ?? member.role}
        disabled={change.isPending}
        onChange={(event) => {
          change.reset();
          setDraft(event.target.value as Role);
        }}
      >
        {ROLES.map((role) => (
          <option key={role} value={role}>
            {ROLE_LABELS[role]}
          </option>
        ))}
      </select>
      {changed && (
        <button
          type="submit"
          className="button primary"
          aria-label={`Save role of ${member.name}`}
          aria-describedby={hintId}
          // Not `disabled`, which would drop the keyboard focus. <Form> already
          // ignores a second submit.
          aria-disabled={change.isPending}
        >
          Save
        </button>
      )}
      {changed && (
        <p className="hint" id={hintId}>
          {ROLE_ABILITIES[draft]}
        </p>
      )}
      {change.isError && (
        <p className="field-error" role="alert">
          {errorMessage(change.error)}
        </p>
      )}
      {confirming && draft && (
        <ConfirmDialog
          title="Change your own role?"
          action="Change my role"
          pending={change.isPending}
          onConfirm={() => change.mutateAsync(draft)}
          onClose={() => {
            setConfirming(false);
            setDraft(null);
            keepFocusInPage(select.current);
          }}
        >
          <p>
            You become {ROLE_LABELS[draft]} in {project.name} and can no longer manage its members or
            API tokens. Only another admin can change that back.
          </p>
        </ConfirmDialog>
      )}
    </Form>
  );
}

function RemoveDialog({ member, onClose }: { member: Member; onClose: () => void }) {
  const project = useProject();
  const members = useUpdateMembers();
  const isSelf = useSession()?.user.id === member.user_id;
  const navigate = useNavigate();
  const remove = useMutation({
    mutationFn: () =>
      request(`/api/v1/projects/${project.id}/members/${member.user_id}`, { method: "DELETE" }),
    onSuccess: async () => {
      if (isSelf) {
        // First to another page: this one has nothing left to show.
        await navigate("/projects", { replace: true, flushSync: true });
        members.leave();
        setNotice(`You left ${project.name}.`);
        return;
      }
      onClose();
      members.remove(member.user_id);
      keepFocusInPage();
    },
  });
  return (
    <ConfirmDialog
      title={isSelf ? "Leave this project?" : `Remove ${member.name}?`}
      action={isSelf ? "Leave project" : "Remove member"}
      pending={remove.isPending}
      error={<FormError error={remove.error} />}
      onConfirm={() => remove.mutateAsync()}
      onClose={onClose}
    >
      <p>
        {isSelf ? "You lose" : `${member.name} loses`} access to {project.name} at once. An admin can
        add {isSelf ? "you" : "them"} again later.
      </p>
      <p>
        API tokens {isSelf ? "you" : "they"} created keep working until an admin revokes them on the
        API tokens page.
      </p>
    </ConfirmDialog>
  );
}
