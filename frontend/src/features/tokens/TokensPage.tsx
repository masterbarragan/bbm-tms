import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { ConfirmLeave } from "../../components/ConfirmLeave";
import { ConfirmDialog } from "../../components/Dialog";
import { SelectField, TextField } from "../../components/Field";
import { Form } from "../../components/Form";
import { Page } from "../../components/Page";
import { RoleField, RoleGuide } from "../../components/Role";
import { Empty, FormError, LoadError, Loading } from "../../components/states";
import { request } from "../../lib/api";
import { keepFocusInPage } from "../../lib/focus";
import { SLUG_FORMAT } from "../../lib/formats";
import { projectKey, useProject } from "../../lib/projects";
import { ROLE_LABELS, hasRole, type Role } from "../../lib/roles";
import { useUpdateList } from "../../lib/useUpdateList";

interface Token {
  id: number;
  name: string;
  kind: "ci" | "agent";
  role: Role;
  created_by: string;
  created_at: string;
  revoked_at: string | null;
}

type CreatedToken = Token & { token: string };

const KIND_LABELS = { ci: "CI pipeline", agent: "AI agent" };
/** A token is never an admin. The server refuses it too. */
const TOKEN_ROLES = ["viewer", "qa_engineer", "qa_lead"] as const;
const formatDate = (value: string) =>
  new Date(value).toLocaleDateString(undefined, { dateStyle: "medium" });

export function TokensPage() {
  const project = useProject();
  if (!hasRole(project.role, "admin")) {
    return (
      <Page title="API tokens">
        <Empty title="Only project admins can manage API tokens">
          <p>Ask an admin of {project.name} if you need one.</p>
        </Empty>
      </Page>
    );
  }
  return <TokensAdmin />;
}

function TokensAdmin() {
  const project = useProject();
  const [created, setCreated] = useState<CreatedToken | null>(null);
  const closeNewToken = () => {
    setCreated(null);
    keepFocusInPage();
  };
  const [revoking, setRevoking] = useState<Token | null>(null);
  const tokens = useQuery({
    queryKey: projectKey(project, "tokens"),
    queryFn: ({ signal }) => request<Token[]>(`/api/v1/projects/${project.id}/tokens`, { signal }),
  });
  return (
    <Page title="API tokens">
      <p className="lead">
        A token lets a CI pipeline or an AI agent work in {project.name} through the API and the MCP
        server. It reaches no other project and cannot manage members or tokens.
      </p>
      {created ? (
        <NewToken token={created} onDone={closeNewToken} />
      ) : (
        tokens.data && <CreateTokenForm onCreated={setCreated} />
      )}
      {tokens.isPending && <Loading label="Loading tokens" />}
      {tokens.isError && !tokens.data && (
        <LoadError error={tokens.error} onRetry={() => void tokens.refetch()} />
      )}
      {tokens.data?.length === 0 && (
        <Empty title="No tokens yet">
          <p>Create one above for each pipeline or agent, so you can revoke them one by one.</p>
        </Empty>
      )}
      {tokens.data && tokens.data.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Used by</th>
                <th scope="col">Role</th>
                <th scope="col">Created</th>
                <th scope="col">Created by</th>
                <th scope="col">Status</th>
                <th scope="col">
                  <span className="visually-hidden">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {tokens.data.map((token) => (
                <tr key={token.id}>
                  <td>
                    <code>{token.name}</code>
                  </td>
                  <td>{KIND_LABELS[token.kind]}</td>
                  <td>{ROLE_LABELS[token.role]}</td>
                  <td>{formatDate(token.created_at)}</td>
                  <td>{token.created_by}</td>
                  <td>{token.revoked_at ? `Revoked ${formatDate(token.revoked_at)}` : "Active"}</td>
                  <td className="row-actions">
                    {!token.revoked_at && (
                      <button
                        type="button"
                        className="button subtle"
                        aria-label={`Revoke ${token.name}`}
                        onClick={() => setRevoking(token)}
                      >
                        Revoke
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {revoking && <RevokeDialog token={revoking} onClose={() => setRevoking(null)} />}
    </Page>
  );
}

function CreateTokenForm({ onCreated }: { onCreated: (token: CreatedToken) => void }) {
  const project = useProject();
  const updateList = useUpdateList();
  const create = useMutation({
    mutationFn: (body: Record<string, string>) =>
      request<CreatedToken>(`/api/v1/projects/${project.id}/tokens`, { method: "POST", body }),
    // Do not keep the token in the mutation cache once this form is gone.
    gcTime: 0,
    onSuccess: (created) => {
      onCreated(created);
      // The secret must not stay behind in the cached list.
      const row = { ...created, token: undefined };
      updateList<Token>(projectKey(project, "tokens"), (tokens) => [row, ...tokens]);
    },
  });
  return (
    <Form
      className="card inline-form"
      aria-label="Create a token"
      onSubmit={(data) =>
        create.mutateAsync({
          name: String(data.get("name")),
          kind: String(data.get("kind")),
          role: String(data.get("role")),
        })
      }
    >
      <TextField
        label="Name"
        name="name"
        hint="Such as gitlab-ci. Small letters, numbers and hyphens. Each name can be used only once in a project, even after its token is revoked."
        {...SLUG_FORMAT}
        minLength={2}
        maxLength={50}
        autoComplete="off"
        error={create.error}
        required
      />
      <SelectField label="Used by" name="kind" error={create.error}>
        <option value="ci">{KIND_LABELS.ci}</option>
        <option value="agent">{KIND_LABELS.agent}</option>
      </SelectField>
      <RoleField roles={TOKEN_ROLES} defaultRole="qa_engineer" error={create.error} />
      <button type="submit" className="button primary" disabled={create.isPending}>
        Create token
      </button>
      <FormError error={create.error} fields={["name", "kind", "role"]} />
      <RoleGuide roles={TOKEN_ROLES} />
    </Form>
  );
}

function NewToken({ token, onDone }: { token: CreatedToken; onDone: () => void }) {
  const [copied, setCopied] = useState<"yes" | "failed" | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => heading.current?.focus(), []);
  async function copy() {
    try {
      await navigator.clipboard.writeText(token.token);
      setCopied("yes");
    } catch {
      input.current?.select();
      setCopied("failed");
    }
  }
  return (
    <section className="card new-token" aria-labelledby="new-token-title">
      <h2 id="new-token-title" ref={heading} tabIndex={-1}>
        Copy the token for {token.name} now
      </h2>
      <p>This is the only time it is shown. If you lose it, revoke it and create another one
        with a different name.</p>
      <div className="copy-row">
        <input
          ref={input}
          readOnly
          aria-label="Token"
          value={token.token}
          onFocus={(event) => event.target.select()}
        />
        <button type="button" className="button primary" onClick={() => void copy()}>
          Copy
        </button>
        <button type="button" className="button" onClick={onDone}>
          Done
        </button>
      </div>
      <p role="status">
        {copied === "yes" && "Copied."}
        {copied === "failed" && "Copying was blocked. The token is selected, so press Ctrl+C."}
      </p>
      <ConfirmLeave title="Leave without the token?">
        <p>
          The token for {token.name} is not shown again after you leave. Copy it first if you have
          not yet.
        </p>
      </ConfirmLeave>
    </section>
  );
}

function RevokeDialog({ token, onClose }: { token: Token; onClose: () => void }) {
  const project = useProject();
  const updateList = useUpdateList();
  const revoke = useMutation({
    mutationFn: () =>
      request(`/api/v1/projects/${project.id}/tokens/${token.id}`, { method: "DELETE" }),
    onSuccess: () => {
      onClose();
      const revoked = { ...token, revoked_at: new Date().toISOString() };
      updateList<Token>(projectKey(project, "tokens"), (tokens) =>
        tokens.map((item) => (item.id === token.id ? revoked : item)),
      );
      keepFocusInPage();
    },
  });
  return (
    <ConfirmDialog
      title={`Revoke ${token.name}?`}
      action="Revoke token"
      pending={revoke.isPending}
      error={<FormError error={revoke.error} />}
      onConfirm={() => revoke.mutateAsync()}
      onClose={onClose}
    >
      <p>Everything that uses this token stops working at once. This cannot be undone.</p>
      <p>The name {token.name} cannot be used again in this project.</p>
    </ConfirmDialog>
  );
}
