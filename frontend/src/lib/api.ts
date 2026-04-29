import { getAccessToken, refreshAccessToken, clearSession } from "./auth";
import { triggerRevocation } from "./session";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "/api";

export class SessionRevokedError extends Error {
  constructor() {
    super("session_revoked");
    this.name = "SessionRevokedError";
  }
}

export function isSessionError(err: unknown): boolean {
  return err instanceof SessionRevokedError;
}

async function doFetch(path: string, options: RequestInit): Promise<Response> {
  const token = getAccessToken();
  const headers: Record<string, string> = { ...(options.headers as Record<string, string>) };
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (!(options.body instanceof FormData)) headers["Content-Type"] = "application/json";
  return fetch(`${API_BASE}${path}`, { ...options, headers });
}

async function fetchAPI(path: string, options: RequestInit = {}): Promise<Response> {
  let res = await doFetch(path, options);
  if (res.status !== 401) return res;

  const body = await res.clone().json().catch(() => ({}));
  const detail = (body && body.detail) || "";

  if (detail === "session_revoked") {
    triggerRevocation();
    throw new SessionRevokedError();
  }

  // invalid_token or unspecified 401 → try refresh once
  const ok = await refreshAccessToken();
  if (ok) {
    res = await doFetch(path, options);
    if (res.status !== 401) return res;
    // 二次 401：视作 revoked
  }

  clearSession();
  triggerRevocation();
  throw new SessionRevokedError();
}

export const api = {
  login: (email: string, password: string) =>
    fetch(`${API_BASE}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    }),
  getTasks: (page = 1, status?: string) => {
    const params = new URLSearchParams({ page: String(page) });
    if (status) params.set("status_filter", status);
    return fetchAPI(`/tasks?${params}`);
  },
  getThroughput: () => fetchAPI("/tasks/stats/throughput"),
  getStatusCounts: () => fetchAPI("/tasks/stats/status-counts"),
  getTask: (id: string) => fetchAPI(`/tasks/${id}`),
  createTask: (file: File, modelPlanId: string) => {
    const form = new FormData();
    form.append("file", file);
    form.append("model_plan_id", modelPlanId);
    return fetchAPI("/tasks", { method: "POST", body: form });
  },
  downloadTask: (id: string) => fetchAPI(`/tasks/${id}/download`),
  bulkDownloadTasks: (ids: string[]) =>
    fetchAPI(`/tasks/bulk-download`, {
      method: "POST",
      body: JSON.stringify({ task_ids: ids }),
    }),
  getChapters: (taskId: string) => fetchAPI(`/tasks/${taskId}/chapters`),
  getVersions: (taskId: string, chapter: number) =>
    fetchAPI(`/tasks/${taskId}/chapters/${chapter}/versions`),
  adoptVersion: (taskId: string, chapter: number, version: number) =>
    fetchAPI(`/tasks/${taskId}/chapters/${chapter}/adopt?version=${version}`, { method: "POST" }),
  regenerateChapter: (
    taskId: string,
    chapter: number,
    prompt: string,
    intensity: 10 | 30 | 50,
  ) =>
    fetchAPI(`/tasks/${taskId}/chapters/${chapter}/regenerate`, {
      method: "POST",
      body: JSON.stringify({ prompt, intensity }),
    }),
  getModelPlans: (opts?: { activeOnly?: boolean }) =>
    fetchAPI(`/admin/model-plans${opts?.activeOnly ? "?active_only=true" : ""}`),
  // Non-admin endpoint for the task-upload picker. Returns active plans
  // for any authenticated user (the /admin variant requires admin role).
  getAvailableModelPlans: () => fetchAPI("/tasks/available-plans"),
  getUsers: () => fetchAPI("/admin/users"),
  createUser: (email: string, password: string, role: string) =>
    fetchAPI("/admin/users", { method: "POST", body: JSON.stringify({ email, password, role }) }),
  createModelPlan: (data: Record<string, string>) =>
    fetchAPI("/admin/model-plans", { method: "POST", body: JSON.stringify(data) }),
  updateModelPlan: (id: string, data: Record<string, string>) =>
    fetchAPI(`/admin/model-plans/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteModelPlan: (id: string) =>
    fetchAPI(`/admin/model-plans/${id}`, { method: "DELETE" }),
  restartTask: (taskId: string) =>
    fetchAPI(`/admin/tasks/${taskId}/restart`, { method: "POST" }),
  retryTask: (taskId: string) =>
    fetchAPI(`/tasks/${taskId}/retry`, { method: "POST" }),
  deleteTask: (taskId: string) =>
    fetchAPI(`/admin/tasks/${taskId}`, { method: "DELETE" }),
  getModelHealth: () => fetchAPI("/admin/model-health"),
  triggerModelHealthCheck: () =>
    fetchAPI("/admin/model-health/check", { method: "POST" }),
  getApiKeys: () => fetchAPI("/admin/api-keys"),
  updateApiKey: (provider: string, apiKey: string) =>
    fetchAPI(`/admin/api-keys/${provider}`, {
      method: "PUT",
      body: JSON.stringify({ api_key: apiKey }),
    }),
  deleteApiKey: (provider: string) =>
    fetchAPI(`/admin/api-keys/${provider}`, { method: "DELETE" }),
};
