"use client";
import { useState, useRef, DragEvent, ChangeEvent } from "react";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { api } from "@/lib/api";

interface ModelPlan {
  id: string;
  plan_name: string;
}

export default function NewTaskPage() {
  const router = useRouter();
  const [file, setFile] = useState<File | null>(null);
  const [modelPlans, setModelPlans] = useState<ModelPlan[]>([]);
  const [selectedPlan, setSelectedPlan] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api.getModelPlans().then(async (res) => {
      if (res.ok) {
        const data = await res.json();
        const plans: ModelPlan[] = Array.isArray(data) ? data : data.items ?? [];
        setModelPlans(plans);
        if (plans.length > 0) setSelectedPlan(plans[0].id);
      }
    });
  }, []);

  function validateFile(f: File): string {
    if (!f.name.endsWith(".txt")) return "Only .txt files are accepted.";
    if (f.size > 5 * 1024 * 1024) return "File must be smaller than 5 MB.";
    return "";
  }

  function handleFileChange(f: File) {
    const err = validateFile(f);
    if (err) { setError(err); setFile(null); return; }
    setError("");
    setFile(f);
  }

  function onInputChange(e: ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0];
    if (f) handleFileChange(f);
  }

  function onDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setDragging(false);
    const f = e.dataTransfer.files?.[0];
    if (f) handleFileChange(f);
  }

  async function handleSubmit() {
    if (!file) { setError("Please select a file."); return; }
    if (!selectedPlan) { setError("Please select a model plan."); return; }
    setLoading(true);
    setError("");
    try {
      const res = await api.createTask(file, selectedPlan);
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        setError(data.detail || "Failed to create task.");
        return;
      }
      const data = await res.json();
      router.push(`/tasks/${data.id}`);
    } catch {
      setError("Network error. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="max-w-xl mx-auto p-6">
      <div className="mb-6 flex items-center gap-2">
        <button onClick={() => router.back()} className="text-gray-500 hover:text-gray-700 text-sm">
          ← Back
        </button>
        <h1 className="text-2xl font-bold text-gray-800">New Analysis Task</h1>
      </div>

      <div className="bg-white shadow-md rounded-lg p-6 space-y-6">
        {/* Drop zone */}
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-2">Novel File (.txt, max 5 MB)</label>
          <div
            onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDrop}
            onClick={() => inputRef.current?.click()}
            className={`border-2 border-dashed rounded-lg p-8 text-center cursor-pointer transition-colors ${
              dragging ? "border-blue-500 bg-blue-50" : "border-gray-300 hover:border-blue-400 hover:bg-gray-50"
            }`}
          >
            <input
              ref={inputRef}
              type="file"
              accept=".txt"
              className="hidden"
              onChange={onInputChange}
            />
            {file ? (
              <div className="text-green-700 font-medium">
                <p className="text-lg">{file.name}</p>
                <p className="text-sm text-gray-500 mt-1">{(file.size / 1024).toFixed(1)} KB</p>
              </div>
            ) : (
              <div className="text-gray-400">
                <p className="text-lg mb-1">Drag & drop a .txt file here</p>
                <p className="text-sm">or click to browse</p>
              </div>
            )}
          </div>
        </div>

        {/* Model plan */}
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-2" htmlFor="plan">
            Model Plan
          </label>
          {modelPlans.length === 0 ? (
            <p className="text-sm text-gray-400">Loading model plans...</p>
          ) : (
            <select
              id="plan"
              value={selectedPlan}
              onChange={(e) => setSelectedPlan(e.target.value)}
              className="w-full border border-gray-300 rounded-md px-3 py-2 focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              {modelPlans.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.plan_name}
                </option>
              ))}
            </select>
          )}
        </div>

        {error && (
          <p className="text-sm text-red-600 bg-red-50 border border-red-200 rounded-md px-3 py-2">
            {error}
          </p>
        )}

        <button
          onClick={handleSubmit}
          disabled={loading || !file}
          className="w-full bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white font-medium py-2 rounded-md transition-colors"
        >
          {loading ? "Uploading..." : "Start Analysis"}
        </button>
      </div>
    </div>
  );
}
