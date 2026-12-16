import type { RunRequest, RunResponse } from "./types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "http://localhost:8000";

async function post<T>(path: string, body: unknown): Promise<T> {
  const resp = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!resp.ok) {
    let detail = `Request failed (${resp.status}).`;
    try {
      const data = await resp.json();
      if (data?.detail) detail = String(data.detail);
      else if (data?.error) detail = String(data.error);
    } catch {
      // ignore non-JSON error bodies
    }
    throw new Error(detail);
  }
  return (await resp.json()) as T;
}

export function createRun(req: RunRequest): Promise<RunResponse> {
  return post<RunResponse>("/runs", req);
}

export function resumeRun(threadId: string, answer: string): Promise<RunResponse> {
  return post<RunResponse>(`/runs/${encodeURIComponent(threadId)}/resume`, { answer });
}
