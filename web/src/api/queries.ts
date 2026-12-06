import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  cancelRun,
  createRun,
  getBestSignals,
  getRun,
  getTrials,
  listRuns,
  patchRun,
} from "./client";
import type { RunInput } from "./client";

export function useRuns(token: string) {
  return useQuery({
    queryKey: ["runs"],
    queryFn: () => listRuns(token),
    enabled: Boolean(token),
  });
}

export function useRun(token: string, id: string) {
  return useQuery({
    queryKey: ["runs", id],
    queryFn: () => getRun(token, id),
    enabled: Boolean(id),
  });
}

export function useTrials(token: string, id: string) {
  return useQuery({
    queryKey: ["runs", id, "trials"],
    queryFn: () => getTrials(token, id),
    enabled: Boolean(id),
    refetchInterval: 3000,
  });
}

export function useBestSignals(token: string, id: string, ready: boolean) {
  return useQuery({
    queryKey: ["runs", id, "signals"],
    queryFn: () => getBestSignals(token, id),
    enabled: Boolean(id) && ready,
    retry: false,
    refetchInterval: (query) =>
      query.state.status === "success" ? false : 1000,
  });
}

export function useRunActions(token: string) {
  const queryClient = useQueryClient();
  const refresh = async (id: string) => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["runs"] }),
      queryClient.invalidateQueries({ queryKey: ["runs", id] }),
      queryClient.invalidateQueries({ queryKey: ["runs", id, "trials"] }),
    ]);
  };
  return {
    create: useMutation({
      mutationFn: (input: RunInput) => createRun(token, input),
    }),
    cancel: useMutation({
      mutationFn: (id: string) => cancelRun(token, id),
      onSuccess: (run) => refresh(run.id),
    }),
    patch: useMutation({
      mutationFn: ({
        id,
        name,
        n_trials,
      }: {
        id: string;
        name: string;
        n_trials: number;
      }) => patchRun(token, id, { name, n_trials }),
      onSuccess: (run) => refresh(run.id),
    }),
  };
}
