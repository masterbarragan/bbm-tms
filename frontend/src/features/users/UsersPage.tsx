import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Dialog } from "../../components/Dialog";
import { NewPasswordField, TextField } from "../../components/Field";
import { Form } from "../../components/Form";
import { Page } from "../../components/Page";
import { Empty, FormError, LoadError, Loading } from "../../components/states";
import { request } from "../../lib/api";
import { useSession, type User } from "../../lib/session";
import { useUpdateList } from "../../lib/useUpdateList";

export function UsersPage() {
  const session = useSession();
  if (!session?.user.is_superadmin) {
    return (
      <Page title="Users">
        <Empty title="Only superadmins can manage users" />
      </Page>
    );
  }
  return <UsersAdmin />;
}

function UsersAdmin() {
  const [creating, setCreating] = useState(false);
  const users = useQuery({
    queryKey: ["users"],
    queryFn: ({ signal }) => request<User[]>("/api/v1/users", { signal }),
  });
  return (
    <Page
      title="Users"
      actions={
        <button type="button" className="button primary" onClick={() => setCreating(true)}>
          New user
        </button>
      }
    >
      <p className="lead">
        A new user sees no projects until a project admin adds them on that project's Members page.
      </p>
      {users.isPending && <Loading label="Loading users" />}
      {users.isError && !users.data && (
        <LoadError error={users.error} onRetry={() => void users.refetch()} />
      )}
      {users.data && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Email</th>
                <th scope="col">Superadmin</th>
              </tr>
            </thead>
            <tbody>
              {users.data.map((user) => (
                <tr key={user.id}>
                  <td>{user.name}</td>
                  <td>{user.email}</td>
                  <td>{user.is_superadmin ? "Yes" : "No"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {creating && <NewUserDialog onClose={() => setCreating(false)} />}
    </Page>
  );
}

function NewUserDialog({ onClose }: { onClose: () => void }) {
  const updateList = useUpdateList();
  const create = useMutation({
    mutationFn: (body: Record<string, string>) =>
      request<User>("/api/v1/users", { method: "POST", body }),
    onSuccess: (user) => {
      onClose();
      updateList<User>(["users"], (users) => [...users, user]);
    },
  });
  return (
    <Dialog title="New user" onClose={onClose}>
      <Form
        onSubmit={(data) =>
          create.mutateAsync({
            name: String(data.get("name")),
            email: String(data.get("email")),
            password: String(data.get("password")),
          })
        }
      >
        <TextField label="Name" name="name" maxLength={100} error={create.error} required />
        <TextField label="Email" name="email" type="email" error={create.error} required />
        <NewPasswordField
          label="Password"
          name="password"
          hint="At least 12 characters. Check it, then pass it on safely: it cannot be changed or reset yet."
          minLength={12}
          maxLength={128}
          error={create.error}
          required
        />
        <FormError error={create.error} fields={["name", "email", "password"]} />
        <div className="actions">
          <button type="button" className="button" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="button primary" disabled={create.isPending}>
            Create user
          </button>
        </div>
      </Form>
    </Dialog>
  );
}
