"use client";
import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { useTaskWebSocket } from "@/hooks/useTaskWebSocket";

interface Task {
  id: string;
  file_name: string | null;
  status: string;
  word_count: number | null;
  tier: string | null;
  run_no: number;
  e_group_done: number | null;
  completed_at: string | null;
  created_at: string;
  model_plan_id: string;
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

const FAILED_STATUSES = ["FAILED", "OVERLIMIT", "QUALITY_ERROR"];
const DONE_STATUSES = ["DONE", "DONE_DEGRADED"];

export default function TaskDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [task, setTask] = useState<Task | null>(null);
  const [loading, setLoading] = useState(true);
  const [restarting, setRestarting] = useState(false);
  const [isAdmin, setIsAdmin] = useState(false);
  const progress = useTaskWebSocket(id);

  useEffect(() => {
    // Check if admin by trying to hit admin endpoint
    api.getUsers().then((res) => setIsAdmin(res.ok));
  }, []);

  useEffect(() => {
    api.getTask(id).then(async (res) => {
      if (res.ok) setTask(await res.json());
      else if (res.status === 401) router.push("/login");
      setLoading(false);
    });
  }, [id, router]);

  async function handleDownload() {
    if (!task) return;
    const res = await api.downloadTask(task.id);
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = (task.file_name || "untitled").replace(/\.txt$/, "") + "_analyzed.txt";
    a.click();
    URL.revokeObjectURL(url);
  }

  async function handleRestart() {
    if (!task) return;
    setRestarting(true);
    try {
      const res = await api.restartTask(task.id);
      if (res.ok) {
        const updated = await api.getTask(task.id);
        if (updated.ok) setTask(await updated.json());
      }
    } finally {
      setRestarting(false);
    }
  }

  if (loading) return <div className="text-center py-12 text-gray-500">Loading...</div>;
  if (!task) return <div className="text-center py-12 text-red-500">Task not found.</div>;

  return (
    <div className="max-w-3xl mx-auto p-6">
      <div className="mb-6 flex items-center gap-2">
        <Link href="/dashboard" className="text-gray-500 hover:text-gray-700 text-sm">
          ← Dashboard
        </Link>
        <h1 className="text-2xl font-bold text-gray-800 ml-2">{(task.file_name || "untitled")}</h1>
      </div>

      <div className="bg-white shadow-md rounded-lg p-6 space-y-4">
        <div className="grid grid-cols-2 gap-4 text-sm">
          <div>
            <span className="font-medium text-gray-600">Status</span>
            <div className="mt-1">
              <span className={`inline-flex px-2 py-0.5 rounded-full text-xs font-medium ${getStatusColor(task.status)}`}>
                {task.status}
              </span>
            </div>
          </div>
          <div>
            <span className="font-medium text-gray-600">Word Count</span>
            <p className="mt-1 text-gray-800">{task.word_count != null ? task.word_count.toLocaleString() : "—"}</p>
          </div>
          <div>
            <span className="font-medium text-gray-600">Tier</span>
            <p className="mt-1 text-gray-800">{task.tier || "—"}</p>
          </div>
          <div>
            <span className="font-medium text-gray-600">Run #</span>
            <p className="mt-1 text-gray-800">{task.run_no}</p>
          </div>
          <div>
            <span className="font-medium text-gray-600">Chapters Done (E)</span>
            <p className="mt-1 text-gray-800">{task.e_group_done != null ? task.e_group_done : "—"}</p>
          </div>
          <div>
            <span className="font-medium text-gray-600">Completed At</span>
            <p className="mt-1 text-gray-800">
              {task.completed_at ? new Date(task.completed_at).toLocaleString("zh-CN", { hour12: false }) : "—"}
            </p>
          </div>
          <div>
            <span className="font-medium text-gray-600">Created At</span>
            <p className="mt-1 text-gray-800">
              {new Date(task.created_at).toLocaleString("zh-CN", { hour12: false })}
            </p>
          </div>
        </div>

        {/* WebSocket progress */}
        {progress && task.status.startsWith("PROCESSING_") && (
          <div className="border border-blue-200 rounded-md bg-blue-50 p-4 text-sm">
            <p className="font-medium text-blue-800 mb-2">Live Progress</p>
            <pre className="text-blue-700 text-xs overflow-auto whitespace-pre-wrap">
              {JSON.stringify(progress, null, 2)}
            </pre>
          </div>
        )}

        <div className="flex flex-wrap gap-3 pt-2">
          {DONE_STATUSES.includes(task.status) && (
            <>
              <button
                onClick={handleDownload}
                className="bg-green-600 hover:bg-green-700 text-white px-4 py-2 rounded-md text-sm font-medium transition-colors"
              >
                Download Result
              </button>
              <Link
                href={`/tasks/${task.id}/chapters`}
                className="bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-md text-sm font-medium transition-colors"
              >
                Review Chapters
              </Link>
            </>
          )}
          {isAdmin && FAILED_STATUSES.includes(task.status) && (
            <button
              onClick={handleRestart}
              disabled={restarting}
              className="bg-orange-500 hover:bg-orange-600 disabled:bg-orange-300 text-white px-4 py-2 rounded-md text-sm font-medium transition-colors"
            >
              {restarting ? "Restarting..." : "Restart Task"}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
