import { MutationCache, QueryCache, QueryClient } from "@tanstack/react-query";
import { watchAccess } from "./access";
import { ApiError } from "./api";
import { projectsQuery } from "./projects";

const isRefusal = (error: unknown) =>
  error instanceof ApiError && [403, 404].includes(error.status);

export function createQueryClient() {
  /**
   * A refusal can mean the user's role changed or they left the project, so ask
   * the server again. The fresh list decides: a 404 for one item in a project
   * that is still on it changes nothing. See watchAccess for what follows.
   */
  function refreshAccess(error: unknown) {
    if (isRefusal(error)) {
      void client.invalidateQueries({ queryKey: projectsQuery.queryKey });
    }
  }
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({
      onError: (error, query) => {
        if (query.queryKey[0] !== projectsQuery.queryKey[0]) refreshAccess(error);
      },
    }),
    mutationCache: new MutationCache({
      onError: (error) => {
        refreshAccess(error);
        // The page was out of date. Only a person repeats a change, so unlike
        // for reads, reloading here cannot go round in circles.
        if (isRefusal(error)) void client.invalidateQueries({ queryKey: ["project"] });
      },
    }),
    defaultOptions: {
      queries: {
        staleTime: 10_000,
        networkMode: "always",
        // Keep trying for about 90 seconds, as long as a sleeping server takes.
        // A request that timed out has already waited that long. Changes are
        // never repeated on their own: they may have gone through.
        retry: (count, error) =>
          error instanceof ApiError && error.isTemporary && error.code !== "timeout" && count < 13,
        retryDelay: (count) => Math.min(1000 * 2 ** count, 8000) * (0.75 + Math.random() / 2),
      },
      mutations: { networkMode: "always", retry: false },
    },
  });
  watchAccess(client);
  return client;
}
