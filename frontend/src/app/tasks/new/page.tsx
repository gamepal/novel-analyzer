"use client";
import { useState, useRef, DragEvent, ChangeEvent, useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api, isSessionError } from "@/lib/api";
import AppShell from "@/components/AppShell";

interface ModelPlan {
  id: string;
  plan_name: string;
  stage_b_primary?: string;
  stage_b_fallback?: string;
  stage_cd_primary?: string;
  stage_cd_fallback?: string;
  stage_e_primary?: string;
  stage_e_fallback?: string;
  is_active?: boolean;
  // health_ok joins model_health against this plan's six referenced SKUs:
  //   true  = every referenced model is health-probe OK
  //   false = at least one referenced model is unhealthy
  //   null  = at least one referenced model has not been probed yet
  health_ok?: boolean | null;
}

type ItemStatus = "pending" | "uploading" | "ok" | "failed";

interface QueueItem {
  key: string;
  file: File;
  status: ItemStatus;
  error?: string;
  taskId?: string;
}

const MAX_SIZE_BYTES = 5 * 1024 * 1024;

function validateFile(f: File): string {
  if (!f.name.toLowerCase().endsWith(".txt")) return "仅支持 .txt 文件";
  if (f.size > MAX_SIZE_BYTES) return "文件超过 5MB 上限";
  return "";
}

function fileKey(f: File): string {
  return `${f.name}:${f.size}:${f.lastModified}`;
}

export default function NewTaskPage() {
  const router = useRouter();
  const [queue, setQueue] = useState<QueueItem[]>([]);
  const [modelPlans, setModelPlans] = useState<ModelPlan[]>([]);
  const [selectedPlan, setSelectedPlan] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const loadPlans = async () => {
    try {
      const res = await api.getAvailableModelPlans();
      if (!res.ok) {
        let detail = "";
        try {
          const body = await res.json();
          detail = body?.detail ? `：${body.detail}` : "";
        } catch {}
        setError(`无法加载模型方案 (HTTP ${res.status})${detail}。请重试或联系管理员。`);
        return;
      }
      const data = await res.json();
      const plans: ModelPlan[] = Array.isArray(data)
        ? data
        : Array.isArray((data as { items?: unknown })?.items)
          ? ((data as { items: ModelPlan[] }).items)
          : [];
      setModelPlans(plans);
      if (plans.length > 0) {
        // Default to the first plan whose model chain is healthy AND
        // hasn't been admin-deactivated, so submitting immediately can't
        // accidentally launch on a broken or retired profile.
        const firstHealthy = plans.find(
          (p) => p.health_ok === true && p.is_active !== false,
        );
        setSelectedPlan((cur) => cur || (firstHealthy ?? plans[0]).id);
      } else {
        setError("当前没有可用的模型方案。请联系管理员在「管理 / 模型方案」中创建至少一个方案。");
      }
    } catch (err) {
      setError(`模型方案加载失败：${(err as Error)?.message ?? err}`);
    }
  };

  useEffect(() => {
    void loadPlans();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function addFiles(list: FileList | File[]) {
    setError("");
    const incoming = Array.from(list);
    setQueue((prev) => {
      const seen = new Set(prev.map((q) => q.key));
      const next: QueueItem[] = [...prev];
      const problems: string[] = [];
      for (const f of incoming) {
        const k = fileKey(f);
        if (seen.has(k)) continue;
        const err = validateFile(f);
        if (err) {
          problems.push(`${f.name}: ${err}`);
          continue;
        }
        next.push({ key: k, file: f, status: "pending" });
        seen.add(k);
      }
      if (problems.length) setError(problems.join("；"));
      return next;
    });
  }

  function onInputChange(e: ChangeEvent<HTMLInputElement>) {
    if (e.target.files) addFiles(e.target.files);
    // 允许同样文件再次选择
    if (inputRef.current) inputRef.current.value = "";
  }

  function onDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setDragging(false);
    if (e.dataTransfer.files) addFiles(e.dataTransfer.files);
  }

  function removeItem(key: string) {
    setQueue((prev) => prev.filter((q) => q.key !== key));
  }

  function clearDone() {
    setQueue((prev) => prev.filter((q) => q.status !== "ok"));
  }

  async function handleSubmit() {
    const pendingItems = queue.filter((q) => q.status === "pending" || q.status === "failed");
    if (pendingItems.length === 0) {
      setError("请先添加待上传的 TXT 文件");
      return;
    }
    if (!selectedPlan) {
      setError("请选择模型方案");
      return;
    }
    setLoading(true);
    setError("");

    for (const item of pendingItems) {
      setQueue((prev) =>
        prev.map((q) => (q.key === item.key ? { ...q, status: "uploading", error: undefined } : q)),
      );
      try {
        const res = await api.createTask(item.file, selectedPlan);
        if (res.ok) {
          const data = await res.json();
          setQueue((prev) =>
            prev.map((q) =>
              q.key === item.key ? { ...q, status: "ok", taskId: data.id } : q,
            ),
          );
        } else {
          const body = await res.json().catch(() => ({}));
          const msg = body.detail || `上传失败 (${res.status})`;
          setQueue((prev) =>
            prev.map((q) =>
              q.key === item.key ? { ...q, status: "failed", error: msg } : q,
            ),
          );
        }
      } catch (err) {
        if (isSessionError(err)) {
          setLoading(false);
          return;
        }
        setQueue((prev) =>
          prev.map((q) =>
            q.key === item.key ? { ...q, status: "failed", error: "网络错误" } : q,
          ),
        );
      }
    }

    setLoading(false);
  }

  const stats = {
    total: queue.length,
    pending: queue.filter((q) => q.status === "pending").length,
    uploading: queue.filter((q) => q.status === "uploading").length,
    ok: queue.filter((q) => q.status === "ok").length,
    failed: queue.filter((q) => q.status === "failed").length,
  };

  const hasWork = stats.pending > 0 || stats.failed > 0;
  const allDone = stats.total > 0 && stats.ok === stats.total;

  return (
    <AppShell crumbs={[{ label: "任务总览", href: "/dashboard" }, { label: "上传任务" }]}>
      <div style={{ padding: 22, display: "flex", flexDirection: "column", gap: 16, maxWidth: 900 }}>
        {/* Header */}
        <div>
          <Link href="/dashboard" className="btn ghost">
            <span className="mono">←</span> 返回
          </Link>
          <div
            className="mono"
            style={{
              fontSize: 10.5,
              letterSpacing: "0.12em",
              color: "var(--fg-mute)",
              textTransform: "uppercase",
              marginTop: 10,
            }}
          >
            工作台 / 上传
          </div>
          <h1 style={{ margin: "4px 0 0", fontSize: 22, fontWeight: 600 }}>上传任务</h1>
          <div style={{ fontSize: 12, color: "var(--fg-mute)", marginTop: 4 }}>
            TXT 多文件 ≤ 5MB/个 · 5,000–1,000,000 字 · UTF-8 自动转码 · 模型方案启动后冻结
          </div>
        </div>

        {/* Drop zone */}
        <div
          className="card"
          style={{
            padding: 30,
            borderStyle: "dashed",
            textAlign: "center",
            cursor: "pointer",
            background: dragging
              ? "color-mix(in oklch, var(--accent) 5%, var(--bg-elev))"
              : "var(--bg-elev)",
            borderColor: dragging ? "var(--accent)" : "var(--line)",
          }}
          onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          onClick={() => inputRef.current?.click()}
        >
          <input
            ref={inputRef}
            type="file"
            accept=".txt"
            multiple
            style={{ display: "none" }}
            onChange={onInputChange}
          />
          <div className="mono" style={{ fontSize: 28, color: "var(--fg-mute)" }}>↥</div>
          <div style={{ fontSize: 14, marginTop: 8 }}>
            拖拽一个或多个 TXT 到此处，或{" "}
            <span style={{ color: "var(--accent)", cursor: "pointer" }}>点击选择</span>
          </div>
          <div className="mono" style={{ fontSize: 11, color: "var(--fg-dim)", marginTop: 6 }}>
            支持批量上传 · 相同文件自动去重
          </div>
        </div>

        {/* Queue */}
        {queue.length > 0 && (
          <div className="card">
            <div className="card-h">
              <span className="t">上传队列 · {stats.total}</span>
              <div className="spacer" />
              <span className="mono" style={{ fontSize: 11, color: "var(--fg-mute)" }}>
                待处理 {stats.pending} · 上传中 {stats.uploading} · 成功 {stats.ok} · 失败 {stats.failed}
              </span>
              {stats.ok > 0 && (
                <button
                  className="btn ghost"
                  onClick={clearDone}
                  style={{ marginLeft: 10, fontSize: 11 }}
                >
                  清除已完成
                </button>
              )}
            </div>
            <div style={{ display: "flex", flexDirection: "column" }}>
              {queue.map((q) => (
                <div
                  key={q.key}
                  style={{
                    display: "grid",
                    gridTemplateColumns: "1fr 100px 110px 60px",
                    gap: 12,
                    padding: "10px 14px",
                    alignItems: "center",
                    borderTop: "1px solid var(--line)",
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div
                      style={{
                        fontSize: 13,
                        overflow: "hidden",
                        textOverflow: "ellipsis",
                        whiteSpace: "nowrap",
                      }}
                    >
                      {q.file.name}
                    </div>
                    <div
                      className="mono"
                      style={{ fontSize: 10.5, color: "var(--fg-dim)", marginTop: 2 }}
                    >
                      {(q.file.size / 1024).toFixed(1)} KB
                      {q.status === "failed" && q.error && (
                        <span style={{ color: "var(--danger)", marginLeft: 8 }}>· {q.error}</span>
                      )}
                      {q.status === "ok" && q.taskId && (
                        <>
                          {" · "}
                          <Link
                            href={`/tasks/${q.taskId}`}
                            style={{ color: "var(--accent)" }}
                          >
                            查看任务
                          </Link>
                        </>
                      )}
                    </div>
                  </div>
                  <span className="pill neutral" style={{ textTransform: "uppercase" }}>TXT</span>
                  {q.status === "pending" && (
                    <span className="pill neutral"><span className="dot" />等待</span>
                  )}
                  {q.status === "uploading" && (
                    <span className="pill active"><span className="dot" />上传中</span>
                  )}
                  {q.status === "ok" && (
                    <span className="pill success"><span className="dot" />成功</span>
                  )}
                  {q.status === "failed" && (
                    <span className="pill danger"><span className="dot" />失败</span>
                  )}
                  <button
                    className="btn ghost"
                    onClick={() => removeItem(q.key)}
                    disabled={q.status === "uploading"}
                    style={{ fontSize: 11, padding: "4px 8px" }}
                  >
                    移除
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Model plan selector */}
        <div className="card">
          <div className="card-h">
            <span className="t">模型方案 (启动后冻结)</span>
          </div>
          <div className="card-b">
            {modelPlans.length === 0 ? (
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <div className="mono" style={{ fontSize: 11, color: "var(--fg-mute)" }}>
                  {error ? "模型方案未加载" : "正在加载模型方案…"}
                </div>
                <button
                  type="button"
                  className="btn ghost"
                  onClick={() => { setError(""); void loadPlans(); }}
                  style={{ fontSize: 11, padding: "4px 10px" }}
                >
                  重新加载
                </button>
              </div>
            ) : (
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(240px, 1fr))", gap: 10 }}>
                {modelPlans.map((p) => {
                  const selected = selectedPlan === p.id;
                  const inactive = p.is_active === false;
                  // 异常 = at least one referenced model is unhealthy.
                  // null (unprobed) is treated as "available, status pending"
                  // so freshly-added plans aren't dimmed out before the
                  // first health sweep runs.
                  const unhealthy = p.health_ok === false;
                  const dim = unhealthy;
                  let badge: { label: string; tone: "danger" | "neutral" } | null = null;
                  if (unhealthy) badge = { label: "模型异常", tone: "danger" };
                  else if (inactive) badge = { label: "已停用", tone: "neutral" };
                  else if (p.health_ok === null) badge = { label: "待检测", tone: "neutral" };
                  const tooltip = unhealthy
                    ? "此方案引用的模型当前健康检查未通过，不建议使用"
                    : inactive
                      ? "此方案已被管理员停用"
                      : p.health_ok === null
                        ? "尚未完成健康检测"
                        : undefined;
                  // Highlight = healthy AND active (the recommended set).
                  const highlight = p.health_ok === true && !inactive;
                  return (
                    <div
                      key={p.id}
                      onClick={() => setSelectedPlan(p.id)}
                      title={tooltip}
                      style={{
                        padding: 12,
                        border: `1px solid ${
                          selected
                            ? "color-mix(in oklch, var(--accent) 50%, transparent)"
                            : highlight
                              ? "color-mix(in oklch, var(--accent) 25%, var(--line))"
                              : "var(--line)"
                        }`,
                        borderRadius: 5,
                        background: selected
                          ? "color-mix(in oklch, var(--accent) 5%, var(--bg))"
                          : highlight
                            ? "color-mix(in oklch, var(--accent) 2%, var(--bg))"
                            : "var(--bg)",
                        cursor: "pointer",
                        opacity: dim ? 0.45 : 1,
                      }}
                    >
                      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                        <span
                          style={{
                            width: 12,
                            height: 12,
                            borderRadius: "50%",
                            border: "2px solid var(--accent)",
                            background: selected ? "var(--accent)" : "transparent",
                            flexShrink: 0,
                          }}
                        />
                        <strong style={{ fontSize: 13, flex: 1 }}>{p.plan_name}</strong>
                        {badge && (
                          <span
                            className="pill"
                            style={{
                              fontSize: 10,
                              padding: "1px 6px",
                              border: `1px solid ${badge.tone === "danger" ? "var(--danger)" : "var(--line)"}`,
                              color: badge.tone === "danger" ? "var(--danger)" : "var(--fg-mute)",
                              background: "transparent",
                              flexShrink: 0,
                            }}
                          >
                            {badge.label}
                          </span>
                        )}
                      </div>
                      {(p.stage_b_primary || p.stage_cd_primary || p.stage_e_primary) && (
                        <dl className="kv" style={{ marginTop: 10 }}>
                          {p.stage_b_primary && (
                            <>
                              <dt>B</dt>
                              <dd className="mono" style={{ fontSize: 11 }}>{p.stage_b_primary}</dd>
                            </>
                          )}
                          {p.stage_cd_primary && (
                            <>
                              <dt>C/D</dt>
                              <dd className="mono" style={{ fontSize: 11 }}>{p.stage_cd_primary}</dd>
                            </>
                          )}
                          {p.stage_e_primary && (
                            <>
                              <dt>E</dt>
                              <dd className="mono" style={{ fontSize: 11 }}>{p.stage_e_primary}</dd>
                            </>
                          )}
                        </dl>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>

        {error && (
          <div
            className="pill danger"
            style={{ padding: "8px 12px", fontSize: 12, alignSelf: "flex-start", whiteSpace: "normal" }}
          >
            {error}
          </div>
        )}

        <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, alignItems: "center" }}>
          {allDone && (
            <button
              className="btn primary"
              onClick={() => router.push("/dashboard")}
            >
              返回任务总览
            </button>
          )}
          {!allDone && (
            <>
              <Link href="/dashboard" className="btn">取消</Link>
              <button
                className="btn primary"
                onClick={handleSubmit}
                disabled={loading || !hasWork || !selectedPlan}
              >
                {loading
                  ? `上传中 ${stats.ok}/${stats.total}…`
                  : stats.failed > 0
                    ? `重试失败 (${stats.failed})`
                    : `启动 ${stats.pending} 个任务`}
              </button>
            </>
          )}
        </div>
      </div>
    </AppShell>
  );
}
