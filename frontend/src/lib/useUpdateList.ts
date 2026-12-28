import { useQueryClient, type QueryKey } from "@tanstack/react-query";

/**
 * Call this from onSuccess to show a finished change at once and reload the
 * list in the background. Never await the reload there: reads retry for 90
 * seconds, and a change that worked would look stuck.
 */
export function useUpdateList() {
  const queryClient = useQueryClient();
  return function updateList<T>(queryKey: QueryKey, update: (items: T[]) => T[]) {
    queryClient.setQueryData<T[]>(queryKey, (items) => items && update(items));
    void queryClient.invalidateQueries({ queryKey });
  };
}
