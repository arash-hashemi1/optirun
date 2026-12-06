import { fetchEventSource } from "@microsoft/fetch-event-source";
import type { components } from "./schema";

export type Run = components["schemas"]["RunOut"];
export type Trial = components["schemas"]["TrialOut"];
export type RunInput = components["schemas"]["RunCreate"];
export type CostDraft = {
  code: string;
  explanation: string;
  cited_sections: string[];
};
export type BestSignals = { signals: Record<string, number[]> };

const baseUrl = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

async function request<T>(
  path: string,
  token?: string,
  init: RequestInit = {},
): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, {
    ...init,
    headers: {
      ...(init.body ? { "Content-Type": "application/json" } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...init.headers,
    },
  });
  if (!response.ok) {
    const body = (await response.json().catch(() => ({}))) as {
      detail?: string;
    };
    throw new Error(body.detail ?? `Request failed (${response.status})`);
  }
  return (await response.json()) as T;
}

export async function login(username: string): Promise<string> {
  const result = await request<{ access_token: string }>(
    "/api/v1/auth/dev-login",
    undefined,
    {
      method: "POST",
      body: JSON.stringify({ username }),
    },
  );
  return result.access_token;
}

export const listRuns = (token: string) =>
  request<Run[]>("/api/v1/runs", token);
export const getRun = (token: string, id: string) =>
  request<Run>(`/api/v1/runs/${id}`, token);
export const getTrials = (token: string, id: string) =>
  request<Trial[]>(`/api/v1/runs/${id}/trials`, token);
export const getBestSignals = (token: string, id: string) =>
  request<BestSignals>(`/api/v1/runs/${id}/signals`, token);
export const createRun = (token: string, run: RunInput) =>
  request<Run>("/api/v1/runs", token, {
    method: "POST",
    body: JSON.stringify(run),
  });
export const patchRun = (
  token: string,
  id: string,
  patch: { name: string; n_trials: number },
) =>
  request<Run>(`/api/v1/runs/${id}`, token, {
    method: "PATCH",
    body: JSON.stringify(patch),
  });
export const cancelRun = (token: string, id: string) =>
  request<Run>(`/api/v1/runs/${id}/cancel`, token, { method: "POST" });

export const draftCost = (token: string, goal: string, scenario: string) =>
  request<CostDraft>("/api/v1/cost-functions/draft", token, {
    method: "POST",
    body: JSON.stringify({ goal, scenario }),
  });

export function connectRunEvents(
  token: string,
  id: string,
  onEvent: (type: string, data: Record<string, unknown>) => void,
  signal: AbortSignal,
): void {
  void fetchEventSource(`${baseUrl}/api/v1/runs/${id}/events`, {
    headers: { Authorization: `Bearer ${token}` },
    signal,
    openWhenHidden: true,
    onmessage(message) {
      try {
        onEvent(
          message.event,
          JSON.parse(message.data) as Record<string, unknown>,
        );
      } catch {
        onEvent(message.event, { message: message.data });
      }
    },
    onerror(error) {
      if (signal.aborted) return;
      throw error;
    },
  });
}
