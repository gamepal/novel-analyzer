"use client";
import { useEffect, useState, FormEvent } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";

interface ModelPlan {
  id: string;
  plan_name: string;
  stage_b_primary: string;
  stage_b_fallback: string | null;
  stage_cd_primary: string;
  stage_cd_fallback: string | null;
  stage_e_primary: string;
  stage_e_fallback: string | null;
  created_at: string;
}

const EMPTY_FORM = {
  plan_name: "",
  stage_b_primary: "",
  stage_b_fallback: "",
  stage_cd_primary: "",
  stage_cd_fallback: "",
  stage_e_primary: "",
  stage_e_fallback: "",
};

export default function AdminModelPlansPage() {
  const router = useRouter();
  const [plans, setPlans] = useState<ModelPlan[]>([]);
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState(EMPTY_FORM);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  async function loadPlans() {
    const res = await api.getModelPlans();
    if (res.ok) {
      const data = await res.json();
      setPlans(Array.isArray(data) ? data : data.items ?? []);
    } else if (res.status === 401 || res.status === 403) {
      router.push("/dashboard");
    }
    setLoading(false);
  }

  useEffect(() => { loadPlans(); }, []);

  function handleChange(key: keyof typeof EMPTY_FORM, value: string) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setError("");
    setSuccess("");
    setCreating(true);
    try {
      const payload: Record<string, string> = {};
      for (const [k, v] of Object.entries(form)) {
        if (v.trim()) payload[k] = v.trim();
      }
      const res = await api.createModelPlan(payload);
      if (res.ok) {
        setSuccess("Model plan created successfully.");
        setForm(EMPTY_FORM);
        await loadPlans();
      } else {
        const data = await res.json().catch(() => ({}));
        setError(data.detail || "Failed to create model plan.");
      }
    } catch {
      setError("Network error.");
    } finally {
      setCreating(false);
    }
  }

  const fields: Array<{ key: keyof typeof EMPTY_FORM; label: string; required?: boolean }> = [
    { key: "plan_name", label: "Plan Name", required: true },
    { key: "stage_b_primary", label: "Stage B Primary", required: true },
    { key: "stage_b_fallback", label: "Stage B Fallback" },
    { key: "stage_cd_primary", label: "Stage C/D Primary", required: true },
    { key: "stage_cd_fallback", label: "Stage C/D Fallback" },
    { key: "stage_e_primary", label: "Stage E Primary", required: true },
    { key: "stage_e_fallback", label: "Stage E Fallback" },
  ];

  return (
    <div className="max-w-5xl mx-auto p-6">
      <div className="mb-6 flex items-center gap-2">
        <Link href="/dashboard" className="text-gray-500 hover:text-gray-700 text-sm">
          ← Dashboard
        </Link>
        <h1 className="text-2xl font-bold text-gray-800 ml-2">Admin — Model Plans</h1>
        <Link
          href="/admin/users"
          className="ml-auto text-sm text-blue-600 hover:underline"
        >
          Users →
        </Link>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Plans list */}
        <div className="bg-white shadow-md rounded-lg overflow-hidden">
          <div className="px-4 py-3 border-b border-gray-200">
            <h2 className="font-semibold text-gray-700">Existing Plans</h2>
          </div>
          {loading ? (
            <div className="p-4 text-gray-400 text-sm">Loading...</div>
          ) : plans.length === 0 ? (
            <div className="p-4 text-gray-400 text-sm">No model plans yet.</div>
          ) : (
            <div className="divide-y divide-gray-100">
              {plans.map((plan) => (
                <div key={plan.id} className="px-4 py-3 text-sm">
                  <div className="font-medium text-gray-800 mb-1">{plan.plan_name}</div>
                  <div className="text-xs text-gray-500 space-y-0.5">
                    <p><span className="font-medium">B:</span> {plan.stage_b_primary}{plan.stage_b_fallback ? ` / ${plan.stage_b_fallback}` : ""}</p>
                    <p><span className="font-medium">C/D:</span> {plan.stage_cd_primary}{plan.stage_cd_fallback ? ` / ${plan.stage_cd_fallback}` : ""}</p>
                    <p><span className="font-medium">E:</span> {plan.stage_e_primary}{plan.stage_e_fallback ? ` / ${plan.stage_e_fallback}` : ""}</p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Create plan form */}
        <div className="bg-white shadow-md rounded-lg p-5">
          <h2 className="font-semibold text-gray-700 mb-4">Create New Plan</h2>
          <form onSubmit={handleCreate} className="space-y-3">
            {fields.map(({ key, label, required }) => (
              <div key={key}>
                <label className="block text-sm font-medium text-gray-600 mb-1">
                  {label}{required && <span className="text-red-500 ml-0.5">*</span>}
                </label>
                <input
                  type="text"
                  required={required}
                  value={form[key]}
                  onChange={(e) => handleChange(key, e.target.value)}
                  className="w-full border border-gray-300 rounded-md px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                  placeholder={required ? label : `${label} (optional)`}
                />
              </div>
            ))}

            {error && (
              <p className="text-sm text-red-600 bg-red-50 border border-red-200 rounded-md px-3 py-2">
                {error}
              </p>
            )}
            {success && (
              <p className="text-sm text-green-700 bg-green-50 border border-green-200 rounded-md px-3 py-2">
                {success}
              </p>
            )}
            <button
              type="submit"
              disabled={creating}
              className="w-full bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white font-medium py-2 rounded-md text-sm transition-colors"
            >
              {creating ? "Creating..." : "Create Plan"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
