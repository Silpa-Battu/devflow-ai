// All calls to the DevFlow AI backend live here.
import type { Assessment, Health, PullImport, RepoInfo, ReviewJob, Summary } from "./types";

// Requests go to the dashboard's own /api route; next.config.ts forwards them to the backend.
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "/api";

export class ApiError extends Error {}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...options,
      headers: { "Content-Type": "application/json", ...(options?.headers ?? {}) },
    });
  } catch {
    throw new ApiError("Cannot reach the DevFlow backend. Is uvicorn running on port 8000?");
  }
  if (!response.ok) {
    let detail = `Request failed (${response.status}).`;
    try {
      const body: unknown = await response.json();
      if (body && typeof body === "object" && "detail" in body) {
        const d = (body as { detail: unknown }).detail;
        detail = typeof d === "string" ? d : JSON.stringify(d);
      }
    } catch {
      // keep the generic message
    }
    throw new ApiError(detail);
  }
  return (await response.json()) as T;
}

const post = <T,>(path: string, body: unknown) =>
  request<T>(path, { method: "POST", body: JSON.stringify(body) });

export const api = {
  health: () => request<Health>("/health"),
  summary: () => request<Summary>("/dashboard/summary"),
  getAssessment: (id: string) => request<Assessment>(`/assessments/${id}`),
  importPull: (url: string) => post<PullImport>("/pulls/import", { url }),
  importRepo: (url: string) => post<RepoInfo>("/repositories/import", { url }),
  assess: (repoId: string, body: { pr_number?: number; review_id?: string }) =>
    post<Assessment>(`/repositories/${repoId}/assessments`, body),
  listAssessments: (repoId: string) => request<Assessment[]>(`/repositories/${repoId}/assessments`),
  startPullReview: (repoId: string, pr: number) =>
    post<ReviewJob>(`/repositories/${repoId}/pulls/${pr}/reviews?max_files=1`, {}),
  startReview: (repoId: string) => post<ReviewJob>(`/repositories/${repoId}/reviews`, { max_files: 1 }),
  getReview: (id: string) => request<ReviewJob>(`/reviews/${id}`),
  decide: (id: string, decision: "approve" | "reject", reviewer: string, note: string) =>
    post<Assessment>(`/assessments/${id}/decision`, { decision, reviewer, note }),
  reportUrl: (id: string) => `${API_URL}/assessments/${id}/report.md`,
};
