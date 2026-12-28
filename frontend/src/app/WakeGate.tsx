import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { LoadError, Loading } from "../components/states";
import { request } from "../lib/api";

/**
 * Holds the app back until the server answers /health once. On free hosting the
 * first visit after a quiet period has to wait for the server to start.
 */
export function WakeGate({ children }: { children: ReactNode }) {
  const health = useQuery({
    queryKey: ["health"],
    queryFn: ({ signal }) =>
      request("/health", { signal: AbortSignal.any([signal, AbortSignal.timeout(75_000)]) }),
    staleTime: Infinity,
    gcTime: Infinity,
  });
  if (health.isSuccess) return children;
  return (
    <main className="centered">
      {health.isError ? (
        <LoadError error={health.error} onRetry={() => void health.refetch()} />
      ) : (
        <Loading label="Connecting to the server" />
      )}
    </main>
  );
}
