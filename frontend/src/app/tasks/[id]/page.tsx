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
  tier: string | null;
  run_no: number;
  e_group_done: number | null;
  completed_at: string | null;
  created_at: string;
  model_plan_id: string;
  tokens_used: number | null;
  tokens_cap: number | null;
  flagged_count: number | null;
  degraded_cards: number | null;
  consistency_flags: number | null;
}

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

function describeFailure(status: string, flaggedCount: number): { title: string; detail: string } {
  if (status === "QUALITY_ERROR") {
    return {
      title: "质量熔断器触发",
      detail: `已标记章节数 ${flaggedCount} 已达到熔断阈值（≥31），Stage E 主动终止以避免继续浪费 token。请检查下方标记原因，调整模型/提示词后手动重启任务。`,
    };
  }
  if (status === "OVERLIMIT") {
    return {
      title: "Token 超限",
      detail: "任务累计消耗的 token 数已超过预算上限。可在后台调整模型方案（改用更便宜的 fallback）或缩短原文后重跑。",
    };
  }
  if (status === "FAILED") {
    return {
      title: "任务运行失败",
      detail: "某个阶段抛出不可恢复异常。详细错误请查看 worker 日志（`docker compose logs worker` 或管理后台的审计日志）。可尝试手动重启。",
    };
  }
  return { title: "任务异常", detail: "" };
}

export default function TaskDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [task, setTask] = useState<Task | null>(null);
  const [loading, setLoading] = useState(true);
  const [restarting, setRestarting] = useState(false);
  const [isAdmin, setIsAdmin] = useState(false);
  const [downloading, setDownloading] = useState(false);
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
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = (task.file_name || "untitled").replace(/\.txt$/, "") + "_analyzed.txt";
      a.click();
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
        </div>

        {/* Failure reason banner */}
        {FAILED_STATUSES.includes(task.status) && (() => {
          const info = describeFailure(task.status, task.flagged_count ?? 0);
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
                  {/* Show E progress if available */}
                  {p.key === "E" && task.e_group_done != null && (
                    <div
                      className="mono"
                      style={{ marginTop: 6, fontSize: 10.5, color: "var(--fg-mute)" }}
                    >
                      {task.e_group_done}/60 章完成
                    </div>
                  )}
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
                  <dd className="mono" style={{ fontSize: 11 }}>{task.model_plan_id || "—"}</dd>
                  <dt>运行</dt>
                  <dd className="mono">#{task.run_no}</dd>
                  <dt>E 阶段完成</dt>
                  <dd className="mono tnum">{task.e_group_done != null ? `${task.e_group_done}/60` : "—"}</dd>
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
                    tone: "warn",
                    label: "已标记章节",
                    value: task.flagged_count ?? 0,
                    cap: 60,
                    desc: "熔断阈值 ≥31",
                  },
                  {
                    tone: "neutral",
                    label: "降级节点卡",
                    value: task.degraded_cards ?? 0,
                    cap: 128,
                    desc: "B 阶段 JSON 解析失败",
                  },
                  {
                    tone: "neutral",
                    label: "consistency_flag",
                    value: task.consistency_flags ?? 0,
                    cap: 60,
                    desc: "D 阶段一致性标记",
                  },
                ].map((f) => {
                  const color =
                    f.tone === "warn"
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
                        <span style={{ color: "var(--fg-dim)", fontSize: 11 }}> / {f.cap}</span>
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
