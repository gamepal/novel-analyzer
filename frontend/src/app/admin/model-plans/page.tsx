"use client";
import { useEffect, useState, FormEvent } from "react";
import { useRouter } from "next/navigation";
import { api, isSessionError } from "@/lib/api";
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
  const [editingId, setEditingId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [health, setHealth] = useState<
    Record<string, { is_ok: boolean; error_message: string | null; checked_at: string; latency_ms: number | null }>
  >({});
  const [healthRefreshing, setHealthRefreshing] = useState(false);
  const [apiKeys, setApiKeys] = useState<
    Array<{
      provider: string;
      has_override: boolean;
      masked_key: string;
      effective_source: string;
      updated_at: string | null;
    }>
  >([]);
  const [keyDraft, setKeyDraft] = useState<Record<string, string>>({});
  const [keyBusy, setKeyBusy] = useState<string | null>(null);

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

  async function loadHealth() {
    try {
      const res = await api.getModelHealth();
      if (!res.ok) return;
      const rows: Array<{
        model_name: string;
        is_ok: boolean;
        error_message: string | null;
        checked_at: string;
        latency_ms: number | null;
      }> = await res.json();
      const map: typeof health = {};
      for (const r of rows) {
        map[r.model_name] = {
          is_ok: r.is_ok,
          error_message: r.error_message,
          checked_at: r.checked_at,
          latency_ms: r.latency_ms,
        };
      }
      setHealth(map);
    } catch { /* silent */ }
  }

  useEffect(() => {
    loadHealth();
    const iv = setInterval(loadHealth, 60_000);
    return () => clearInterval(iv);
  }, []);

  async function loadApiKeys() {
    try {
      const res = await api.getApiKeys();
      if (!res.ok) return;
      setApiKeys(await res.json());
    } catch { /* silent */ }
  }

  useEffect(() => { loadApiKeys(); }, []);

  async function saveApiKey(provider: string) {
    const value = (keyDraft[provider] || "").trim();
    if (!value) {
      setError("API Key 不能为空");
      return;
    }
    setKeyBusy(provider);
    try {
      const res = await api.updateApiKey(provider, value);
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        setError(body?.detail || `保存失败（${res.status}）`);
        return;
      }
      setKeyDraft((prev) => {
        const next = { ...prev };
        delete next[provider];
        return next;
      });
      setSuccess(`${provider} API Key 已更新`);
      await loadApiKeys();
    } catch {
      setError("保存失败：网络错误");
    } finally {
      setKeyBusy(null);
    }
  }

  async function revertApiKey(provider: string) {
    if (!confirm(`确认清除 ${provider} 的后台覆盖值？\n清除后将回退到部署时配置的环境变量。`)) return;
    setKeyBusy(provider);
    try {
      const res = await api.deleteApiKey(provider);
      if (!res.ok && res.status !== 204) {
        const body = await res.json().catch(() => ({}));
        setError(body?.detail || `清除失败（${res.status}）`);
        return;
      }
      setSuccess(`${provider} 已回退到环境变量`);
      await loadApiKeys();
    } catch {
      setError("清除失败：网络错误");
    } finally {
      setKeyBusy(null);
    }
  }

  async function triggerHealthCheck() {
    if (healthRefreshing) return;
    setHealthRefreshing(true);
    try {
      await api.triggerModelHealthCheck();
      // Give the worker a few seconds to upsert rows before refreshing.
      setTimeout(loadHealth, 5000);
    } finally {
      // Release UI lock after the visible delay.
      setTimeout(() => setHealthRefreshing(false), 5000);
    }
  }

  function renderHealthDot(model: string | null | undefined) {
    if (!model) return null;
    const h = health[model];
    let color = "var(--fg-dim)";
    let title = `${model}：尚未检测`;
    if (h) {
      color = h.is_ok ? "#22c55e" : "#ef4444";
      const when = new Date(h.checked_at + (/[zZ]|[+-]\d\d:?\d\d$/.test(h.checked_at) ? "" : "Z"))
        .toLocaleString();
      title = h.is_ok
        ? `${model}：正常（${h.latency_ms ?? "?"}ms，${when}）`
        : `${model}：异常（${when}）\n${h.error_message ?? ""}`;
    }
    return (
      <span
        title={title}
        aria-label={title}
        style={{
          display: "inline-block",
          width: 8,
          height: 8,
          borderRadius: "50%",
          background: color,
          marginRight: 6,
          verticalAlign: "middle",
        }}
      />
    );
  }

  function handleChange(key: keyof typeof EMPTY_FORM, value: string) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  function resetForm() {
    setForm(EMPTY_FORM);
    setEditingId(null);
    setShowForm(false);
    setError("");
    setSuccess("");
  }

  function startEdit(plan: ModelPlan) {
    setForm({
      plan_name: plan.plan_name,
      stage_b_primary: plan.stage_b_primary ?? "",
      stage_b_fallback: plan.stage_b_fallback ?? "",
      stage_cd_primary: plan.stage_cd_primary ?? "",
      stage_cd_fallback: plan.stage_cd_fallback ?? "",
      stage_e_primary: plan.stage_e_primary ?? "",
      stage_e_fallback: plan.stage_e_fallback ?? "",
    });
    setEditingId(plan.id);
    setShowForm(true);
    setError("");
    setSuccess("");
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setSuccess("");
    setCreating(true);
    try {
      const payload: Record<string, string> = {};
      for (const [k, v] of Object.entries(form)) {
        payload[k] = v.trim();
      }
      const res = editingId
        ? await api.updateModelPlan(editingId, payload)
        : await api.createModelPlan(payload);
      if (res.ok) {
        setSuccess(editingId ? "模型方案已更新。" : "模型方案创建成功。");
        resetForm();
        await loadPlans();
      } else {
        const data = await res.json().catch(() => ({}));
        setError(data.detail || (editingId ? "更新模型方案失败。" : "创建模型方案失败。"));
      }
    } catch (err) {
      if (!isSessionError(err)) setError("网络错误，请重试。");
    } finally {
      setCreating(false);
    }
  }

  async function handleDelete(plan: ModelPlan) {
    if (!confirm(`确认删除模型方案「${plan.plan_name}」？此操作不可撤销。`)) return;
    setDeletingId(plan.id);
    setError("");
    setSuccess("");
    try {
      const res = await api.deleteModelPlan(plan.id);
      if (res.ok || res.status === 204) {
        setSuccess(`已删除「${plan.plan_name}」`);
        if (editingId === plan.id) resetForm();
        await loadPlans();
      } else {
        const data = await res.json().catch(() => ({}));
        setError(data.detail || "删除失败。");
      }
    } catch (err) {
      if (!isSessionError(err)) setError("网络错误，请重试。");
    } finally {
      setDeletingId(null);
    }
  }

  const fields: Array<{ key: keyof typeof EMPTY_FORM; label: string; required?: boolean }> = [
    { key: "plan_name", label: "方案名", required: true },
    { key: "stage_b_primary", label: "Stage B 主模型", required: true },
    { key: "stage_b_fallback", label: "Stage B 兜底" },
    { key: "stage_cd_primary", label: "Stage C/D 主模型", required: true },
    { key: "stage_cd_fallback", label: "Stage C/D 兜底" },
    { key: "stage_e_primary", label: "Stage E 主模型", required: true },
    { key: "stage_e_fallback", label: "Stage E 兜底" },
  ];

  return (
    <AppShell
      crumbs={[{ label: "任务总览", href: "/dashboard" }, { label: "管理后台" }, { label: "模型方案" }]}
    >
      <div style={{ padding: 22, display: "flex", flexDirection: "column", gap: 16 }}>
        {/* Header */}
        <div style={{ display: "flex", alignItems: "flex-end", gap: 16 }}>
          <div>
            <div
              className="mono"
              style={{ fontSize: 10.5, letterSpacing: "0.12em", color: "var(--fg-mute)", textTransform: "uppercase" }}
            >
              管理后台 / 模型方案
            </div>
            <h1 style={{ margin: "4px 0 0", fontSize: 22, fontWeight: 600 }}>模型方案</h1>
          </div>
          <div style={{ flex: 1 }} />
          <button
            className="btn"
            onClick={triggerHealthCheck}
            disabled={healthRefreshing}
            title="立即发起一次模型健康检测（后台异步运行，几秒后刷新）"
          >
            {healthRefreshing ? "检测中…" : "检测模型健康"}
          </button>
          <button
            className="btn primary"
            onClick={() => {
              if (showForm) resetForm();
              else {
                setForm(EMPTY_FORM);
                setEditingId(null);
                setShowForm(true);
              }
            }}
          >
            {showForm ? "取消" : "+ 新建方案"}
          </button>
        </div>

        {/* Page-level feedback banner.
            Without this, errors raised from row-level actions (delete /
            edit-trigger) would only render inside the create form, so
            failures looked silent when the form was closed. */}
        {!showForm && (error || success) && (
          <div
            className={`pill ${error ? "danger" : "success"}`}
            style={{
              padding: "8px 12px",
              fontSize: 12,
              whiteSpace: "normal",
              display: "flex",
              alignItems: "center",
              gap: 10,
            }}
          >
            <span style={{ flex: 1 }}>{error || success}</span>
            <button
              className="btn sm ghost"
              onClick={() => {
                setError("");
                setSuccess("");
              }}
              style={{ fontSize: 11 }}
            >
              关闭
            </button>
          </div>
        )}

        {/* Create form */}
        {showForm && (
          <div className="card">
            <div className="card-h">
              <span className="t">{editingId ? "编辑模型方案" : "新建模型方案"}</span>
            </div>
            <div className="card-b">
              <form onSubmit={handleSubmit} style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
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
                      placeholder={required ? label : `${label}（可选）`}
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
                    <button type="button" className="btn" onClick={resetForm}>
                      取消
                    </button>
                    <button type="submit" className="btn primary" disabled={creating}>
                      {creating
                        ? (editingId ? "保存中…" : "创建中…")
                        : (editingId ? "保存更改" : "创建方案")}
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
              加载中…
            </div>
          ) : (
            <table className="tbl">
              <thead>
                <tr>
                  <th>方案</th>
                  <th>B 主 / 兜底</th>
                  <th>C·D 主 / 兜底</th>
                  <th>E 主 / 兜底</th>
                  <th style={{ width: 100 }}>创建时间</th>
                  <th style={{ width: 140, textAlign: "right" }}>操作</th>
                </tr>
              </thead>
              <tbody>
                {plans.length === 0 && (
                  <tr>
                    <td colSpan={6} style={{ textAlign: "center", padding: 40, color: "var(--fg-mute)" }}>
                      暂无模型方案
                    </td>
                  </tr>
                )}
                {plans.map((plan) => (
                  <tr key={plan.id} style={{ cursor: "default" }} onClick={(e) => e.stopPropagation()}>
                    <td style={{ color: "var(--fg)", fontWeight: 500 }}>{plan.plan_name}</td>
                    <td className="mono" style={{ fontSize: 11 }}>
                      {renderHealthDot(plan.stage_b_primary)}{plan.stage_b_primary}
                      {plan.stage_b_fallback ? (
                        <span style={{ color: "var(--fg-dim)" }}>
                          {" / "}{renderHealthDot(plan.stage_b_fallback)}{plan.stage_b_fallback}
                        </span>
                      ) : ""}
                    </td>
                    <td className="mono" style={{ fontSize: 11 }}>
                      {renderHealthDot(plan.stage_cd_primary)}{plan.stage_cd_primary}
                      {plan.stage_cd_fallback ? (
                        <span style={{ color: "var(--fg-dim)" }}>
                          {" / "}{renderHealthDot(plan.stage_cd_fallback)}{plan.stage_cd_fallback}
                        </span>
                      ) : ""}
                    </td>
                    <td className="mono" style={{ fontSize: 11 }}>
                      {renderHealthDot(plan.stage_e_primary)}{plan.stage_e_primary}
                      {plan.stage_e_fallback ? (
                        <span style={{ color: "var(--fg-dim)" }}>
                          {" / "}{renderHealthDot(plan.stage_e_fallback)}{plan.stage_e_fallback}
                        </span>
                      ) : ""}
                    </td>
                    <td className="mono tnum" style={{ fontSize: 10.5, color: "var(--fg-mute)" }}>
                      {new Date(plan.created_at).toLocaleDateString("zh-CN")}
                    </td>
                    <td style={{ textAlign: "right" }}>
                      <div style={{ display: "inline-flex", gap: 6 }}>
                        <button
                          className="btn sm"
                          onClick={() => startEdit(plan)}
                          disabled={deletingId === plan.id}
                          style={{ fontSize: 11, padding: "4px 10px" }}
                        >
                          编辑
                        </button>
                        <button
                          className="btn sm"
                          onClick={() => handleDelete(plan)}
                          disabled={deletingId === plan.id}
                          style={{
                            fontSize: 11,
                            padding: "4px 10px",
                            color: "var(--danger)",
                            borderColor: "color-mix(in oklch, var(--danger) 40%, var(--line))",
                          }}
                        >
                          {deletingId === plan.id ? "删除中…" : "删除"}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        {/* Third-party API keys — placed after the plans table so admins
            reach them by scrolling past the primary list. */}
        <div className="card">
          <div className="card-h">
            <span className="t">三方 API Key</span>
            <div className="spacer" />
            <span className="mono" style={{ fontSize: 10.5, color: "var(--fg-mute)" }}>
              留空保存会被拒绝，使用「清除覆盖」回到环境变量
            </span>
          </div>
          <div className="card-b" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            {apiKeys.map((k) => (
              <div
                key={k.provider}
                style={{
                  display: "grid",
                  gridTemplateColumns: "120px 1fr auto auto",
                  alignItems: "center",
                  gap: 10,
                  padding: "8px 0",
                  borderTop: "1px solid var(--line)",
                }}
              >
                <div>
                  <div style={{ fontSize: 13, fontWeight: 500 }}>{k.provider}</div>
                  <div className="mono" style={{ fontSize: 10.5, color: "var(--fg-mute)" }}>
                    {k.effective_source === "db"
                      ? `DB · 更新于 ${k.updated_at ? new Date(k.updated_at).toLocaleString() : "—"}`
                      : k.effective_source === "env"
                      ? "环境变量"
                      : "未配置"}
                    {" · "}当前值 {k.masked_key}
                  </div>
                </div>
                <input
                  type="password"
                  placeholder={`输入 ${k.provider} 的新 API Key`}
                  value={keyDraft[k.provider] ?? ""}
                  onChange={(e) => setKeyDraft((prev) => ({ ...prev, [k.provider]: e.target.value }))}
                  className="mono"
                  style={{ fontSize: 12, padding: "5px 8px", width: "100%" }}
                  autoComplete="new-password"
                />
                <button
                  className="btn sm primary"
                  onClick={() => saveApiKey(k.provider)}
                  disabled={keyBusy === k.provider || !(keyDraft[k.provider] || "").trim()}
                >
                  {keyBusy === k.provider ? "保存中…" : "保存"}
                </button>
                <button
                  className="btn sm"
                  onClick={() => revertApiKey(k.provider)}
                  disabled={keyBusy === k.provider || !k.has_override}
                  title={k.has_override ? "清除数据库覆盖，回退到环境变量" : "当前已是环境变量，无可清除"}
                >
                  清除覆盖
                </button>
              </div>
            ))}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
