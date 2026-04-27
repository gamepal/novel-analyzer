"use client";
import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { useTaskWebSocket } from "@/hooks/useTaskWebSocket";
import AppShell from "@/components/AppShell";
import StatusPill from "@/components/StatusPill";

interface Task {
  id: string;
  file_name: string | null;
  file_hash: string | null;
  status: string;
  word_count: number | null;
  output_word_count: number | null;
  chapters_completed: number | null;
  tier: string | null;
  run_no: number;
  e_group_done: number | null;
  completed_at: string | null;
  created_at: string;
  model_plan_id: string;
  model_plan_name: string | null;
  tokens_used: number | null;
  tokens_cap: number | null;
  flagged_count: number | null;
  degraded_cards: number | null;
  consistency_flags: number | null;
  failed_at_stage: string | null;
  failure_reason: string | null;
  auto_retry_count: number;
  next_auto_retry_at: string | null;
}

const TOTAL_CHAPTERS = 60;

interface WsProgress {
  stage?: string;
  e_group_done?: number;
  message?: string;
  [key: string]: unknown;
}

function fmtNum(n: number | null | undefined): string {
  if (n == null) return "—";
  if (n >= 1_000_000) return (n / 1_000_000).toFixed(2) + "M";
  if (n >= 1_000) return (n / 1_000).toFixed(1) + "k";
  return String(n);
}

function fmtWords(n: number | null | undefined): string {
  if (n == null) return "—";
  if (n >= 10000) return (n / 10000).toFixed(1) + "万";
  return String(n);
}

const STAGES = [
  { key: "B", name: "层级摘要", detail: "递归摘要 + 节点卡" },
  { key: "C", name: "骨架重构", detail: "风格 · 框架 · 人物" },
  { key: "D", name: "Beat Sheet", detail: "60章规划" },
  { key: "E", name: "逐章扩写", detail: "章节内容生成" },
  { key: "F", name: "封装输出", detail: "格式化 + 保存" },
];

const STAGE_ORDER = ["PROCESSING_B", "PROCESSING_C", "PROCESSING_D", "PROCESSING_E", "PROCESSING_F"];

function getPipelineStages(status: string): Array<{ key: string; status: "done" | "active" | "pending" }> {
  const activeIdx = STAGE_ORDER.indexOf(status);
  return STAGES.map((s, i) => ({
    key: s.key,
    status:
      status === "DONE" || status === "DONE_DEGRADED"
        ? "done"
        : i < activeIdx
        ? "done"
        : i === activeIdx
        ? "active"
        : "pending",
  }));
}

const FAILED_STATUSES = ["FAILED", "OVERLIMIT", "QUALITY_ERROR"];
const DONE_STATUSES = ["DONE", "DONE_DEGRADED"];

interface FlaggedChapter {
  chapter: number;
  title: string | null;
  word_count: number | null;
  flag_reason: string[];
}

const FLAG_REASON_LABELS: Record<string, string> = {
  word_count: "字数不在 900–1300 区间",
  new_character: "出现白名单外的新角色",
  consistency_flag: "与前后章一致性异常",
};

function describeFlag(reason: string): string {
  return FLAG_REASON_LABELS[reason] ?? reason;
}

function describeFailure(
  status: string,
  flaggedCount: number,
  failureReason: string | null,
  failedAtStage: string | null,
): { title: string; detail: string; reason: string | null } {
  const stageHint = failedAtStage ? `（阶段 ${failedAtStage}）` : "";
  if (status === "QUALITY_ERROR") {
    return {
      title: "质量熔断器触发",
      detail: `已标记章节数 ${flaggedCount} 已达到熔断阈值（≥31），Stage E 主动终止以避免继续浪费 token。请检查下方标记原因，调整模型/提示词后手动重启任务。`,
      reason: failureReason,
    };
  }
  if (status === "OVERLIMIT") {
    return {
      title: "Token 超限",
      detail: "任务累计消耗的 token 数已超过预算上限。可在后台调整模型方案（改用更便宜的 fallback）或缩短原文后重跑。",
      reason: failureReason,
    };
  }
  if (status === "FAILED") {
    return {
      title: `任务运行失败${stageHint}`,
      detail: failureReason
        ? "某个阶段抛出不可恢复异常，详情见下方。可尝试手动继续。"
        : "某个阶段抛出不可恢复异常。详细错误请查看 worker 日志（`docker compose logs worker` 或管理后台的审计日志）。可尝试手动重启。",
      reason: failureReason,
    };
  }
  return { title: "任务异常", detail: "", reason: failureReason };
}

export default function TaskDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [task, setTask] = useState<Task | null>(null);
  const [loading, setLoading] = useState(true);
  const [restarting, setRestarting] = useState(false);
  const [isAdmin, setIsAdmin] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [flaggedChapters, setFlaggedChapters] = useState<FlaggedChapter[]>([]);
  const rawProgress = useTaskWebSocket(id);
  const progress = rawProgress as WsProgress | null;

  useEffect(() => {
    api.getUsers().then((res) => setIsAdmin(res.ok));
  }, []);

  useEffect(() => {
    api.getTask(id).then(async (res) => {
      if (res.ok) setTask(await res.json());
      else if (res.status === 401) router.push("/login");
      setLoading(false);
    });
  }, [id, router]);

  useEffect(() => {
    if (!task || !FAILED_STATUSES.includes(task.status)) return;
    let cancelled = false;
    api.getChapters(id).then(async (res) => {
      if (!res.ok) return;
      const chs: FlaggedChapter[] = await res.json();
      if (cancelled) return;
      setFlaggedChapters(
        chs.filter((c) => (c.flag_reason?.length ?? 0) > 0),
      );
    }).catch(() => { /* 401/网络已由全局模态兜底 */ });
    return () => { cancelled = true; };
  }, [task, id]);

  async function handleDownload() {
    if (!task) return;
    setDownloading(true);
    try {
      const res = await api.downloadTask(task.id);
      if (!res.ok) return;
      const blob = await res.blob();
      // The backend already builds the canonical name
      // "{base}_60章_{plan}_{YYYYMMDD}.txt" and ships it via Content-Disposition
      // (with RFC 5987 UTF-8 encoding). Honour that instead of synthesising a
      // different name client-side — otherwise the download silently diverges
      // from the bulk-download / contract.
      const cd = res.headers.get("content-disposition") || "";
      const utf8Match = cd.match(/filename\*=UTF-8''([^;]+)/i);
      const asciiMatch = cd.match(/filename="([^"]+)"/i);
      const dateStr = (() => {
        const d = task.created_at ? new Date(task.created_at) : new Date();
        const pad = (n: number) => String(n).padStart(2, "0");
        return `${d.getUTCFullYear()}${pad(d.getUTCMonth() + 1)}${pad(d.getUTCDate())}`;
      })();
      const safePlan = (task.model_plan_name || "")
        .replace(/[<>:"/\\|?*\x00-\x1f]/g, "_")
        .trim();
      const fallback =
        (task.file_name || "untitled").replace(/\.txt$/i, "") +
        `_60章${safePlan ? `_${safePlan}` : ""}_${dateStr}.txt`;
      const fname = utf8Match
        ? decodeURIComponent(utf8Match[1])
        : asciiMatch
        ? asciiMatch[1]
        : fallback;
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = fname;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } finally {
      setDownloading(false);
    }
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

  async function handleDelete() {
    if (!task || deleting) return;
    const label = task.file_name?.trim() || task.id.slice(0, 8);
    if (!window.confirm(
      `确认删除任务「${label}」？\n\n` +
      "该操作会清除所有生成章节、节点卡、审计与 token 日志，以及原始上传文件。" +
      "此操作不可恢复。"
    )) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      const res = await api.deleteTask(task.id);
      if (!res.ok && res.status !== 204) {
        const body = await res.json().catch(() => ({}));
        setDeleteError(body?.detail || `删除失败（${res.status}）`);
        return;
      }
      router.push("/dashboard");
    } catch {
      setDeleteError("删除失败：网络错误");
    } finally {
      setDeleting(false);
    }
  }

  if (loading) {
    return (
      <AppShell crumbs={[{ label: "任务总览", href: "/dashboard" }, { label: "任务详情" }]}>
        <div style={{ padding: 40, textAlign: "center", color: "var(--fg-mute)", fontFamily: "var(--font-mono)", fontSize: 12 }}>
          加载中…
        </div>
      </AppShell>
    );
  }

  if (!task) {
    return (
      <AppShell crumbs={[{ label: "任务总览", href: "/dashboard" }, { label: "未找到" }]}>
        <div style={{ padding: 40, textAlign: "center", color: "var(--danger)", fontFamily: "var(--font-mono)" }}>
          未找到任务。
        </div>
      </AppShell>
    );
  }

  const pipeline = getPipelineStages(task.status);
  const tokenPct =
    task.tokens_used != null && task.tokens_cap != null && task.tokens_cap > 0
      ? task.tokens_used / task.tokens_cap
      : null;

  return (
    <AppShell
      crumbs={[
        { label: "任务总览", href: "/dashboard" },
        { label: task.file_name || task.id },
      ]}
    >
      <div style={{ padding: 22, display: "flex", flexDirection: "column", gap: 16 }}>
        {/* Header */}
        <div style={{ display: "flex", alignItems: "flex-start", gap: 14 }}>
          <Link href="/dashboard" className="btn ghost">
            <span className="mono">←</span> 返回
          </Link>
          <div>
            <div
              className="mono"
              style={{ fontSize: 10.5, letterSpacing: "0.12em", color: "var(--fg-mute)", textTransform: "uppercase" }}
            >
              任务 · {task.id.slice(0, 20)} · 第 {task.run_no} 次运行
            </div>
            <h1 style={{ margin: "4px 0 0", fontSize: 22, fontWeight: 600, display: "flex", alignItems: "center", gap: 10 }}>
              {task.file_name || "untitled"}
            </h1>
            <div className="mono" style={{ fontSize: 11, color: "var(--fg-dim)", marginTop: 4 }}>
              {task.file_hash ? `sha256: ${task.file_hash} · ` : ""}
              {fmtWords(task.word_count)} 字 · tier: {task.tier || "—"}
            </div>
          </div>
          <div style={{ flex: 1 }} />
          <StatusPill status={task.status} />
          {DONE_STATUSES.includes(task.status) && (
            <Link href={`/tasks/${task.id}/chapters`} className="btn">
              章节审核
            </Link>
          )}
          {DONE_STATUSES.includes(task.status) && (
            <button className="btn primary" onClick={handleDownload} disabled={downloading}>
              {downloading ? "下载中…" : "下载输出"}
            </button>
          )}
          {isAdmin && FAILED_STATUSES.includes(task.status) && (
            <button className="btn danger" onClick={handleRestart} disabled={restarting}>
              {restarting ? "重启中…" : "重启任务"}
            </button>
          )}
          {isAdmin && (
            <button
              className="btn danger"
              onClick={handleDelete}
              disabled={deleting}
              title="彻底删除该任务及所有生成数据、日志和原始文件（不可恢复）"
            >
              {deleting ? "删除中…" : "删除任务"}
            </button>
          )}
        </div>

        {deleteError && (
          <div
            className="card"
            style={{
              padding: "8px 12px",
              borderColor: "var(--danger, #b00020)",
              color: "var(--danger, #b00020)",
              fontSize: 12,
              display: "flex",
              alignItems: "center",
              gap: 8,
            }}
          >
            <span style={{ flex: 1 }}>{deleteError}</span>
            <button className="btn sm ghost" onClick={() => setDeleteError(null)}>
              关闭
            </button>
          </div>
        )}

        {/* Failure reason banner */}
        {FAILED_STATUSES.includes(task.status) && (() => {
          const info = describeFailure(
            task.status,
            task.flagged_count ?? 0,
            task.failure_reason ?? null,
            task.failed_at_stage ?? null,
          );
          return (
            <div
              className="card"
              style={{
                borderColor: "color-mix(in oklch, var(--danger) 45%, var(--line))",
                background: "color-mix(in oklch, var(--danger) 6%, var(--bg))",
              }}
            >
              <div className="card-h">
                <span className="t" style={{ color: "var(--danger)" }}>
                  ⚠ {info.title}
                </span>
                <div className="spacer" />
                <StatusPill status={task.status} />
              </div>
              <div className="card-b" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                <div style={{ fontSize: 13, lineHeight: 1.6, color: "var(--fg)" }}>
                  {info.detail}
                </div>

                {info.reason && (
                  <pre
                    className="mono"
                    style={{
                      margin: 0,
                      padding: "10px 12px",
                      background: "color-mix(in oklch, var(--danger) 10%, var(--bg))",
                      border: "1px solid color-mix(in oklch, var(--danger) 35%, var(--line))",
                      borderRadius: 4,
                      fontSize: 12,
                      lineHeight: 1.6,
                      color: "var(--fg)",
                      whiteSpace: "pre-wrap",
                      wordBreak: "break-word",
                    }}
                  >
                    {info.reason}
                  </pre>
                )}

                {task.status === "FAILED" && task.next_auto_retry_at && (
                  <div
                    className="mono"
                    style={{
                      fontSize: 11.5,
                      color: "var(--fg-mute)",
                    }}
                  >
                    将自动重试（第 {task.auto_retry_count + 1}/3 次），
                    计划时间：{new Date(
                      /[zZ]|[+-]\d\d:?\d\d$/.test(task.next_auto_retry_at)
                        ? task.next_auto_retry_at
                        : task.next_auto_retry_at + "Z"
                    ).toLocaleString()}
                  </div>
                )}

                {task.status === "QUALITY_ERROR" && flaggedChapters.length > 0 && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                    <div
                      className="mono"
                      style={{ fontSize: 10.5, color: "var(--fg-mute)", textTransform: "uppercase", letterSpacing: "0.08em" }}
                    >
                      已标记章节 · {flaggedChapters.length}
                    </div>
                    <div
                      style={{
                        maxHeight: 220,
                        overflow: "auto",
                        border: "1px solid var(--line)",
                        borderRadius: 4,
                      }}
                    >
                      <table className="tbl" style={{ margin: 0 }}>
                        <thead>
                          <tr>
                            <th style={{ width: 70 }}>章节</th>
                            <th style={{ width: 80 }}>字数</th>
                            <th>标记原因</th>
                          </tr>
                        </thead>
                        <tbody>
                          {flaggedChapters.map((c) => (
                            <tr key={c.chapter}>
                              <td className="mono tnum" style={{ fontSize: 11 }}>
                                第 {c.chapter} 章
                              </td>
                              <td className="mono tnum" style={{ fontSize: 11, color: "var(--fg-mute)" }}>
                                {c.word_count ?? "—"}
                              </td>
                              <td>
                                <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
                                  {c.flag_reason.map((r, i) => (
                                    <span
                                      key={i}
                                      className="pill warn"
                                      style={{ fontSize: 10.5, padding: "2px 8px" }}
                                    >
                                      {describeFlag(r)}
                                    </span>
                                  ))}
                                </div>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
                  <Link href={`/tasks/${task.id}/chapters`} className="btn sm">
                    打开章节审核
                  </Link>
                  {isAdmin && (
                    <span className="mono" style={{ fontSize: 10.5, color: "var(--fg-dim)" }}>
                      管理员可点右上角「重启任务」重跑流水线
                    </span>
                  )}
                </div>
              </div>
            </div>
          );
        })()}

        {/* Pipeline row */}
        <div className="card" style={{ padding: 16 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 14 }}>
            <div
              className="mono"
              style={{ fontSize: 10.5, letterSpacing: "0.1em", color: "var(--fg-mute)", textTransform: "uppercase" }}
            >
              Pipeline · B → F
            </div>
            <div style={{ flex: 1 }} />
            {task.tokens_used != null && (
              <div className="mono" style={{ fontSize: 11, color: "var(--fg-mute)" }}>
                {fmtNum(task.tokens_used)} tokens 已消耗
              </div>
            )}
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(5, 1fr)", gap: 10 }}>
            {pipeline.map((p, i) => {
              const stage = STAGES[i];
              const isActive = p.status === "active";
              const statusColor =
                p.status === "done"
                  ? "var(--ok)"
                  : p.status === "active"
                  ? "var(--accent)"
                  : "var(--fg-dim)";
              const statusBg =
                p.status === "done"
                  ? "var(--ok-bg)"
                  : p.status === "active"
                  ? "var(--accent-bg)"
                  : "var(--bg-elev2)";

              return (
                <div
                  key={p.key}
                  style={{
                    border: `1px solid ${isActive ? "color-mix(in oklch, var(--accent) 50%, transparent)" : "var(--line)"}`,
                    borderRadius: 6,
                    background: isActive
                      ? "color-mix(in oklch, var(--accent) 4%, var(--bg-elev))"
                      : "var(--bg-elev)",
                    padding: 12,
                    position: "relative",
                    overflow: "hidden",
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <div
                      style={{
                        width: 28,
                        height: 28,
                        borderRadius: 4,
                        background: statusBg,
                        color: statusColor,
                        display: "grid",
                        placeItems: "center",
                        fontFamily: "var(--font-mono)",
                        fontWeight: 700,
                        fontSize: 13,
                      }}
                    >
                      {p.key}
                    </div>
                    <div>
                      <div style={{ fontSize: 12.5, fontWeight: 500 }}>{stage.name}</div>
                      <div className="mono" style={{ fontSize: 10, color: "var(--fg-dim)" }}>
                        {stage.detail}
                      </div>
                    </div>
                    <div style={{ flex: 1 }} />
                    {p.status === "done" && (
                      <span className="mono" style={{ color: "var(--ok)", fontSize: 13 }}>✓</span>
                    )}
                    {p.status === "active" && (
                      <span className="mono" style={{ color: "var(--accent)", fontSize: 10 }}>…</span>
                    )}
                  </div>
                  <div className={`bar ${p.status === "done" ? "ok" : ""}`} style={{ marginTop: 10 }}>
                    <span
                      style={{
                        width:
                          p.status === "done"
                            ? "100%"
                            : p.status === "active"
                            ? "55%"
                            : "0%",
                      }}
                    />
                  </div>
                  {/* Stage E sub-progress: chapters completed (NOT groups).
                      Older code used task.e_group_done here, but that field is
                      a 0/1/2 group checkpoint (chapters 1-30, 31-60), so it
                      stayed at "0/60 章完成" until 30 chapters had been
                      generated. Use chapters_completed and blend with the WS
                      live counter so progress increments per chapter. */}
                  {p.key === "E" && (() => {
                    const stored = task.chapters_completed ?? 0;
                    const live =
                      task.status === "PROCESSING_E" &&
                      typeof progress?.chapter === "number"
                        ? (progress.chapter as number)
                        : 0;
                    const done = Math.max(stored, live);
                    if (done === 0 && task.status !== "PROCESSING_E") return null;
                    return (
                      <div
                        className="mono"
                        style={{ marginTop: 6, fontSize: 10.5, color: "var(--fg-mute)" }}
                      >
                        {done}/{TOTAL_CHAPTERS} 章完成
                      </div>
                    );
                  })()}
                </div>
              );
            })}
          </div>
        </div>

        {/* 2-col body */}
        <div style={{ display: "grid", gridTemplateColumns: "1fr 360px", gap: 16, alignItems: "start" }}>
          {/* LEFT */}
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            {/* Live progress (WebSocket) */}
            {progress && task.status.startsWith("PROCESSING_") && (
              <div className="card">
                <div className="card-h">
                  <span className="t">实时进度</span>
                  <div className="spacer" />
                  <span className="pill active"><span className="dot" /> 实时流</span>
                </div>
                <div
                  className="card-b"
                  style={{
                    fontFamily: "var(--font-mono)",
                    fontSize: 11,
                    color: "var(--fg-soft)",
                    lineHeight: 1.7,
                  }}
                >
                  {progress.stage && (
                    <div>
                      <span style={{ color: "var(--fg-mute)" }}>stage </span>
                      <span style={{ color: "var(--accent)" }}>{progress.stage}</span>
                    </div>
                  )}
                  {progress.e_group_done != null && (
                    <div>
                      <span style={{ color: "var(--fg-mute)" }}>e_group_done </span>
                      <span style={{ color: "var(--ok)" }}>{progress.e_group_done}</span>
                    </div>
                  )}
                  {progress.message && (
                    <div style={{ color: "var(--fg-soft)", marginTop: 4 }}>{progress.message}</div>
                  )}
                </div>
              </div>
            )}

            {/* Task info card */}
            <div className="card">
              <div className="card-h"><span className="t">任务信息</span></div>
              <div className="card-b">
                <dl className="kv">
                  <dt>文件名</dt>
                  <dd>{task.file_name || "—"}</dd>
                  <dt>状态</dt>
                  <dd><StatusPill status={task.status} /></dd>
                  <dt>字数</dt>
                  <dd className="mono tnum">{fmtWords(task.word_count)}</dd>
                  <dt>等级</dt>
                  <dd>
                    <span className="pill neutral" style={{ textTransform: "uppercase" }}>
                      {task.tier || "—"}
                    </span>
                  </dd>
                  <dt>创建时间</dt>
                  <dd className="mono tnum" style={{ fontSize: 11.5 }}>
                    {new Date(task.created_at).toLocaleString("zh-CN", { hour12: false })}
                  </dd>
                  {task.completed_at && (
                    <>
                      <dt>完成时间</dt>
                      <dd className="mono tnum" style={{ fontSize: 11.5 }}>
                        {new Date(task.completed_at).toLocaleString("zh-CN", { hour12: false })}
                      </dd>
                    </>
                  )}
                </dl>
              </div>
            </div>
          </div>

          {/* RIGHT */}
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            {/* Runtime */}
            <div className="card">
              <div className="card-h"><span className="t">运行信息</span></div>
              <div className="card-b">
                <dl className="kv">
                  <dt>模型方案</dt>
                  <dd
                    title={task.model_plan_id || ""}
                    style={{ display: "flex", flexDirection: "column", gap: 2 }}
                  >
                    <span style={{ color: "var(--fg)", fontWeight: 500 }}>
                      {task.model_plan_name || "—"}
                    </span>
                    {task.model_plan_id && (
                      <span className="mono" style={{ fontSize: 10.5, color: "var(--fg-dim)" }}>
                        {task.model_plan_id.slice(0, 8)}…
                      </span>
                    )}
                  </dd>
                  <dt>运行</dt>
                  <dd className="mono">#{task.run_no}</dd>
                  {(() => {
                    // 章节完成数：优先用 WS 实时进度（仅当处于 PROCESSING_E 且更高），
                    // 否则用后端聚合的 chapters_completed。
                    const stored = task.chapters_completed ?? 0;
                    const live =
                      task.status === "PROCESSING_E" &&
                      typeof progress?.chapter === "number"
                        ? progress.chapter
                        : 0;
                    const done = Math.max(stored, live as number);
                    const pct = Math.min(100, (done / TOTAL_CHAPTERS) * 100);
                    return (
                      <>
                        <dt>章节完成</dt>
                        <dd style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                          <div
                            className="mono tnum"
                            style={{ display: "flex", justifyContent: "space-between", fontSize: 12 }}
                          >
                            <span style={{ color: "var(--fg)" }}>{done}/{TOTAL_CHAPTERS}</span>
                            <span style={{ color: "var(--fg-mute)" }}>
                              {Math.round(pct)}%
                            </span>
                          </div>
                          <div
                            className={`bar ${
                              done >= TOTAL_CHAPTERS ? "ok" : task.status === "PROCESSING_E" ? "" : ""
                            }`}
                            style={{ height: 6 }}
                          >
                            <span style={{ width: `${pct}%` }} />
                          </div>
                          {task.output_word_count != null && (
                            <span
                              className="mono"
                              style={{ fontSize: 10.5, color: "var(--fg-dim)" }}
                            >
                              累计 {fmtWords(task.output_word_count)} 字
                            </span>
                          )}
                        </dd>
                      </>
                    );
                  })()}
                </dl>
              </div>
              {tokenPct != null && (
                <>
                  <div className="divider" />
                  <div className="card-b">
                    <div
                      className="mono"
                      style={{ fontSize: 10, letterSpacing: "0.08em", color: "var(--fg-mute)", textTransform: "uppercase", marginBottom: 6 }}
                    >
                      Token 消耗
                    </div>
                    <div
                      className={`bar ${tokenPct > 0.9 ? "danger" : tokenPct > 0.7 ? "warn" : ""}`}
                      style={{ height: 8 }}
                    >
                      <span style={{ width: `${tokenPct * 100}%` }} />
                    </div>
                    <div
                      className="mono tnum"
                      style={{ display: "flex", justifyContent: "space-between", marginTop: 4, fontSize: 11, color: "var(--fg-mute)" }}
                    >
                      <span>{fmtNum(task.tokens_used)}</span>
                      <span>{Math.round(tokenPct * 100)}% · cap {fmtNum(task.tokens_cap)}</span>
                    </div>
                  </div>
                </>
              )}
            </div>

            {/* Quality Flags */}
            <div className="card">
              <div className="card-h">
                <span className="t">质量标记</span>
                <div className="spacer" />
                <span className="mono" style={{ fontSize: 11, color: "var(--fg-mute)" }}>
                  {task.flagged_count ?? 0}/60
                </span>
              </div>
              <div className="card-b" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {[
                  {
                    tone: "warn" as const,
                    label: "已标记章节",
                    value: task.flagged_count ?? 0,
                    cap: 60 as number | null,
                    desc: "字数 / 新角色 / 占位符等异常；熔断阈值 ≥31",
                  },
                  {
                    tone: "neutral" as const,
                    label: "降级节点卡",
                    value: task.degraded_cards ?? 0,
                    cap: null,  // 节点卡总数随原文长度变化，分母会误导
                    desc: "B 阶段 JSON 解析失败的卡片数",
                  },
                  {
                    tone: "neutral" as const,
                    label: "一致性标记",
                    value: task.consistency_flags ?? 0,
                    cap: 60 as number | null,
                    desc: "D 阶段相邻章节状态衔接断裂数",
                  },
                ].map((f) => {
                  const color =
                    f.tone === "warn" && f.value > 0
                      ? "var(--warn)"
                      : f.value > 0
                      ? "var(--accent)"
                      : "var(--fg-soft)";
                  return (
                    <div
                      key={f.label}
                      style={{
                        display: "grid",
                        gridTemplateColumns: "1fr auto",
                        gap: 4,
                        padding: "6px 0",
                        borderBottom: "1px dashed var(--line-soft)",
                      }}
                    >
                      <div>
                        <div style={{ fontSize: 12 }}>{f.label}</div>
                        <div className="mono" style={{ fontSize: 10, color: "var(--fg-dim)", marginTop: 2 }}>
                          {f.desc}
                        </div>
                      </div>
                      <div
                        className="mono tnum"
                        style={{ fontSize: 15, color, alignSelf: "center" }}
                      >
                        {f.value}
                        {f.cap != null && (
                          <span style={{ color: "var(--fg-dim)", fontSize: 11 }}> / {f.cap}</span>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
