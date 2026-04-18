"use client";
import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { api } from "@/lib/api";

interface Task {
  id: string;
  file_name: string | null;
  status: string;
  word_count: number | null;
  tier: string | null;
  created_at: string;
}

interface TasksResponse {
  tasks: Task[];
  total: number;
  page: number;
  page_size: number;
}

const STATUS_COLORS: Record<string, string> = {
  DONE: "bg-green-100 text-green-800",
  DONE_DEGRADED: "bg-yellow-100 text-yellow-800",
  FAILED: "bg-red-100 text-red-800",
  OVERLIMIT: "bg-red-100 text-red-800",
  QUALITY_ERROR: "bg-red-100 text-red-800",
  UPLOADED: "bg-gray-100 text-gray-800",
};

function getStatusColor(status: string): string {
  if (STATUS_COLORS[status]) return STATUS_COLORS[status];
  if (status.startsWith("PROCESSING_")) return "bg-blue-100 text-blue-800";
  return "bg-gray-100 text-gray-800";
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString("zh-CN", { hour12: false });
}

export default function DashboardPage() {
  const [data, setData] = useState<TasksResponse | null>(null);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);

  const loadTasks = useCallback(async () => {
    try {
      const res = await api.getTasks(page, statusFilter || undefined);
      if (res.ok) {
        setData(await res.json());
      } else if (res.status === 401) {
        window.location.href = "/login";
      }
    } catch {
      // network error
    } finally {
      setLoading(false);
    }
  }, [page, statusFilter]);

  useEffect(() => {
    loadTasks();
    const interval = setInterval(loadTasks, 10000);
    return () => clearInterval(interval);
  }, [loadTasks]);

  function handleLogout() {
    localStorage.removeItem("token");
    window.location.href = "/login";
  }

  return (
    <div className="max-w-6xl mx-auto p-6">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold text-gray-800">Analysis Tasks</h1>
        <div className="flex gap-3">
          <Link
            href="/tasks/new"
            className="bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-md font-medium transition-colors"
          >
            + New Task
          </Link>
          <Link
            href="/admin/users"
            className="bg-gray-200 hover:bg-gray-300 text-gray-700 px-4 py-2 rounded-md font-medium transition-colors"
          >
            Admin
          </Link>
          <button
            onClick={handleLogout}
            className="text-gray-500 hover:text-gray-700 px-4 py-2 rounded-md font-medium transition-colors"
          >
            Logout
          </button>
        </div>
      </div>

      <div className="mb-4 flex gap-3 items-center">
        <label className="text-sm font-medium text-gray-600">Filter by status:</label>
        <select
          value={statusFilter}
          onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
          className="border border-gray-300 rounded-md px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        >
          <option value="">All</option>
          <option value="UPLOADED">UPLOADED</option>
          <option value="PROCESSING_B">PROCESSING_B</option>
          <option value="PROCESSING_C">PROCESSING_C</option>
          <option value="PROCESSING_D">PROCESSING_D</option>
          <option value="PROCESSING_E">PROCESSING_E</option>
          <option value="PROCESSING_F">PROCESSING_F</option>
          <option value="DONE">DONE</option>
          <option value="DONE_DEGRADED">DONE_DEGRADED</option>
          <option value="FAILED">FAILED</option>
          <option value="OVERLIMIT">OVERLIMIT</option>
          <option value="QUALITY_ERROR">QUALITY_ERROR</option>
        </select>
      </div>

      {loading ? (
        <div className="text-center py-12 text-gray-500">Loading...</div>
      ) : (
        <>
          <div className="bg-white rounded-lg shadow overflow-hidden">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 border-b border-gray-200">
                <tr>
                  <th className="text-left px-4 py-3 font-medium text-gray-600">File</th>
                  <th className="text-left px-4 py-3 font-medium text-gray-600">Status</th>
                  <th className="text-right px-4 py-3 font-medium text-gray-600">Words</th>
                  <th className="text-left px-4 py-3 font-medium text-gray-600">Tier</th>
                  <th className="text-left px-4 py-3 font-medium text-gray-600">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {data?.tasks.length === 0 && (
                  <tr>
                    <td colSpan={5} className="text-center py-8 text-gray-400">No tasks found.</td>
                  </tr>
                )}
                {data?.tasks.map((task) => (
                  <tr key={task.id} className="hover:bg-gray-50 transition-colors">
                    <td className="px-4 py-3">
                      <Link href={`/tasks/${task.id}`} className="text-blue-600 hover:underline font-medium">
                        {task.file_name || "untitled"}
                      </Link>
                    </td>
                    <td className="px-4 py-3">
                      <span className={`inline-flex px-2 py-0.5 rounded-full text-xs font-medium ${getStatusColor(task.status)}`}>
                        {task.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right text-gray-600">
                      {task.word_count != null ? task.word_count.toLocaleString() : "—"}
                    </td>
                    <td className="px-4 py-3 text-gray-600">{task.tier || "—"}</td>
                    <td className="px-4 py-3 text-gray-500">{formatDate(task.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {data && data.total > data.page_size && (
            <div className="flex items-center justify-between mt-4">
              <span className="text-sm text-gray-500">
                Page {data.page} of {Math.ceil(data.total / data.page_size)} ({data.total} total)
              </span>
              <div className="flex gap-2">
                <button
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={page === 1}
                  className="px-3 py-1.5 border border-gray-300 rounded-md text-sm disabled:opacity-50 hover:bg-gray-100 transition-colors"
                >
                  Previous
                </button>
                <button
                  onClick={() => setPage((p) => p + 1)}
                  disabled={page >= Math.ceil(data.total / data.page_size)}
                  className="px-3 py-1.5 border border-gray-300 rounded-md text-sm disabled:opacity-50 hover:bg-gray-100 transition-colors"
                >
                  Next
                </button>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
