import { useMutation } from "@tanstack/react-query";
import { Navigate, useLocation } from "react-router";
import { TextField } from "../../components/Field";
import { Form } from "../../components/Form";
import { FormError } from "../../components/states";
import { request } from "../../lib/api";
import { wasTextKept } from "../../lib/draft";
import { startSession, useEndReason, useSession, type User } from "../../lib/session";
import { useTitle } from "../../lib/useTitle";

interface LoginResponse {
  access_token: string;
  user: User;
}

export function LoginPage() {
  useTitle("Sign in");
  const session = useSession();
  const endReason = useEndReason();
  const textKept = (endReason === "expired" || endReason === "change-lost") && wasTextKept();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? "/";
  const login = useMutation({
    mutationFn: (body: { email: string; password: string }) =>
      request<LoginResponse>("/api/v1/auth/login", { method: "POST", body }),
    onSuccess: ({ access_token, user }) => startSession({ token: access_token, user }),
  });

  if (session) return <Navigate to={from} replace />;

  return (
    <main className="centered">
      <Form
        className="card login"
        onSubmit={(data) =>
          login.mutateAsync({
            email: String(data.get("email")),
            password: String(data.get("password")),
          })
        }
      >
        <h1>Sign in to BBM TMS</h1>
        {textKept && (
          <p className="notice" role="status">
            Your session has expired, and what you typed is not saved yet. It is kept in this tab.
            Sign in with the same account to go on with it.
          </p>
        )}
        {endReason === "expired" && !textKept && !login.isError && (
          <p className="notice" role="status">
            Your session has expired. Sign in again to go on.
          </p>
        )}
        {/* Stays after a wrong password too: nothing else says that work was lost. */}
        {endReason === "change-lost" && !textKept && (
          <p className="notice" role="status">
            Your session has expired, and your last change was not saved. Sign in, then make it
            again.
          </p>
        )}
        <TextField label="Email" name="email" type="email" autoComplete="username" required />
        <TextField
          label="Password"
          name="password"
          type="password"
          autoComplete="current-password"
          required
        />
        <FormError error={login.error} />
        <button type="submit" className="button primary" disabled={login.isPending}>
          {login.isPending ? "Signing in" : "Sign in"}
        </button>
        <p className="muted">
          Need an account? Ask a superadmin. A forgotten password cannot be reset yet.
        </p>
      </Form>
    </main>
  );
}
