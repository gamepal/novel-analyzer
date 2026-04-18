"use client";
import { useEffect, useState, FormEvent } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import AppShell from "@/components/AppShell";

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
  const [showForm, setShowForm] = useState(false);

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
        setShowForm(false);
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
    <AppShell
      crumbs={[{ label: "Dashboard", href: "/dashboard" }, { label: "Admin" }, { label: "模型方案" }]}
    >
      <div style={{ padding: 22, display: "flex", flexDirection: "column", gap: 16 }}>
        {/* Header */}
        <div style={{ display: "flex", alignItems: "flex-end", gap: 16 }}>
          <div>
            <div
              className="mono"
              style={{ fontSize: 10.5, letterSpacing: "0.12em", color: "var(--fg-mute)", textTransform: "uppercase" }}
            >
              Admin / Model Plans
            </div>
            <h1 style={{ margin: "4px 0 0", fontSize: 22, fontWeight: 600 }}>模型方案</h1>
          </div>
          <div style={{ flex: 1 }} />
          <button className="btn primary" onClick={() => setShowForm(!showForm)}>
            {showForm ? "取消" : "+ 新建方案"}
          </button>
        </div>

        {/* Create form */}
        {showForm && (
          <div className="card">
            <div className="card-h">
              <span className="t">新建模型方案</span>
            </div>
            <div className="card-b">
              <form onSubmit={handleCreate} style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                {fields.map(({ key, label, required }) => (
                  <div key={key} style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <label
                      className="mono"
                      style={{ fontSize: 10, color: "var(--fg-mute)", textTransform: "uppercase", letterSpacing: "0.06em" }}
                    >
                      {label}
                      {required && <span style={{ color: "var(--danger)", marginLeft: 2 }}>*</span>}
                    </label>
                    <input
                      type="text"
                      required={required}
                      value={form[key]}
                      onChange={(e) => handleChange(key, e.target.value)}
                      className="input"
                      placeholder={required ? label : `${label} (optional)`}
                    />
                  </div>
                ))}

                <div
                  style={{ gridColumn: "1 / -1", display: "flex", flexDirection: "column", gap: 8, marginTop: 4 }}
                >
                  {error && (
                    <div className="pill danger" style={{ padding: "8px 10px", fontSize: 11, whiteSpace: "normal" }}>
                      {error}
                    </div>
                  )}
                  {success && (
                    <div className="pill success" style={{ padding: "8px 10px", fontSize: 11 }}>
                      {success}
                    </div>
                  )}
                  <div style={{ display: "flex", justifyContent: "flex-end", gap: 10 }}>
                    <button type="button" className="btn" onClick={() => setShowForm(false)}>
                      取消
                    </button>
                    <button type="submit" className="btn primary" disabled={creating}>
                      {creating ? "创建中…" : "创建方案"}
                    </button>
                  </div>
                </div>
              </form>
            </div>
          </div>
        )}

        {/* Plans table */}
        <div className="card" style={{ overflow: "hidden" }}>
          {loading ? (
            <div
              style={{ padding: 40, textAlign: "center", color: "var(--fg-mute)", fontFamily: "var(--font-mono)", fontSize: 12 }}
            >
              Loading…
            </div>
          ) : (
            <table className="tbl">
              <thead>
                <tr>
                  <th>Plan</th>
                  <th>B 主 / 兜底</th>
                  <th>C·D 主 / 兜底</th>
                  <th>E 主 / 兜底</th>
                  <th style={{ width: 100 }}>创建时间</th>
                </tr>
              </thead>
              <tbody>
                {plans.length === 0 && (
                  <tr>
                    <td colSpan={5} style={{ textAlign: "center", padding: 40, color: "var(--fg-mute)" }}>
                      暂无模型方案
                    </td>
                  </tr>
                )}
                {plans.map((plan) => (
                  <tr key={plan.id} style={{ cursor: "default" }} onClick={(e) => e.stopPropagation()}>
                    <td style={{ color: "var(--fg)", fontWeight: 500 }}>{plan.plan_name}</td>
                    <td className="mono" style={{ fontSize: 11 }}>
                      {plan.stage_b_primary}
                      {plan.stage_b_fallback ? (
                        <span style={{ color: "var(--fg-dim)" }}> / {plan.stage_b_fallback}</span>
                      ) : ""}
                    </td>
                    <td className="mono" style={{ fontSize: 11 }}>
                      {plan.stage_cd_primary}
                      {plan.stage_cd_fallback ? (
                        <span style={{ color: "var(--fg-dim)" }}> / {plan.stage_cd_fallback}</span>
                      ) : ""}
                    </td>
                    <td className="mono" style={{ fontSize: 11 }}>
                      {plan.stage_e_primary}
                      {plan.stage_e_fallback ? (
                        <span style={{ color: "var(--fg-dim)" }}> / {plan.stage_e_fallback}</span>
                      ) : ""}
                    </td>
                    <td className="mono tnum" style={{ fontSize: 10.5, color: "var(--fg-mute)" }}>
                      {new Date(plan.created_at).toLocaleDateString("zh-CN")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </AppShell>
  );
}
