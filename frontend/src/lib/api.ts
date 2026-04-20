const API_BASE = process.env.NEXT_PUBLIC_API_URL || "/api";

async function fetchAPI(path: string, options: RequestInit = {}) {
  const token = typeof window !== "undefined" ? localStorage.getItem("token") : null;
  const headers: Record<string, string> = { ...(options.headers as Record<string, string>) };
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (!(options.body instanceof FormData)) headers["Content-Type"] = "application/json";

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (res.status === 401) {
    localStorage.removeItem("token");
    window.location.href = "/login";
    throw new Error("Unauthorized");
  }
  return res;
}

export const api = {
  login: (email: string, password: string) =>
    fetchAPI("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  getTasks: (page = 1, status?: string) => {
    const params = new URLSearchParams({ page: String(page) });
    if (status) params.set("status_filter", status);
    return fetchAPI(`/tasks?${params}`);
  },
  getTask: (id: string) => fetchAPI(`/tasks/${id}`),
  createTask: (file: File, modelPlanId: string) => {
    const form = new FormData();
    form.append("file", file);
    form.append("model_plan_id", modelPlanId);
    return fetchAPI("/tasks", { method: "POST", body: form });
  },
  downloadTask: (id: string) => fetchAPI(`/tasks/${id}/download`),
  getChapters: (taskId: string) => fetchAPI(`/tasks/${taskId}/chapters`),
  getVersions: (taskId: string, chapter: number) =>
    fetchAPI(`/tasks/${taskId}/chapters/${chapter}/versions`),
  adoptVersion: (taskId: string, chapter: number, version: number) =>
    fetchAPI(`/tasks/${taskId}/chapters/${chapter}/adopt?version=${version}`, { method: "POST" }),
  regenerateChapter: (taskId: string, chapter: number, prompt: string) =>
    fetchAPI(`/tasks/${taskId}/chapters/${chapter}/regenerate`, {
      method: "POST",
      body: JSON.stringify({ prompt }),
    }),
  getModelPlans: () => fetchAPI("/admin/model-plans"),
  getUsers: () => fetchAPI("/admin/users"),
  createUser: (email: string, password: string, role: string) =>
    fetchAPI("/admin/users", { method: "POST", body: JSON.stringify({ email, password, role }) }),
  createModelPlan: (data: Record<string, string>) =>
    fetchAPI("/admin/model-plans", { method: "POST", body: JSON.stringify(data) }),
  restartTask: (taskId: string) =>
    fetchAPI(`/admin/tasks/${taskId}/restart`, { method: "POST" }),
};
