"use client";
import { useEffect, useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import AppShell from "@/components/AppShell";
import Kpi from "@/components/Kpi";
import StatusPill from "@/components/StatusPill";

interface Task {
  id: string;
  file_name: string | null;
  file_hash: string | null;
  status: string;
  word_count: number | null;
  tier: string | null;
  run_no: number;
  tokens_used: number | null;
  tokens_cap: number | null;
  flagged_count: number | null;
  created_at: string;
}

interface TasksResponse {
  tasks: Task[];
  total: number;
  page: number;
  page_size: number;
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

function getProgress(status: string): number {
  const map: Record<string, number> = {
    UPLOADED: 0,
    PROCESSING_B: 0.15,
    PROCESSING_C: 0.35,
    PROCESSING_D: 0.5,
    PROCESSING_E: 0.75,
    PROCESSING_F: 0.95,
    DONE: 1,
    DONE_DEGRADED: 1,
    FAILED: 0,
    OVERLIMIT: 0,
    QUALITY_ERROR: 0,
  };
  return map[status] ?? 0;
}

function getBarTone(status: string): string {
  if (["FAILED", "OVERLIMIT", "QUALITY_ERROR"].includes(status)) return "danger";
  if (status === "DONE" || status === "DONE_DEGRADED") return "ok";
  return "";
}

type FilterKey = "all" | "running" | "done" | "fail";

interface Throughput {
  buckets: number[];
  bucket_count: number;
  window_start: string;
  window_end: string;
  today_total: number;
  current_hour_total: number;
}

interface StatusCounts {
  total: number;
  running: number;
  done: number;
  failed: number;
}

export default function DashboardPage() {
  const router = useRouter();
  const [data, setData] = useState<TasksResponse | null>(null);
  const [throughputData, setThroughputData] = useState<Throughput | null>(null);
  const [statusCounts, setStatusCounts] = useState<StatusCounts | null>(null);
  const [page, setPage] = useState(1);
  const [filter, setFilter] = useState<FilterKey>("all");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);

  const statusFilter =
    filter === "running"
      ? "PROCESSING_B,PROCESSING_C,PROCESSING_D,PROCESSING_E,PROCESSING_F,UPLOADED"
      : filter === "done"
      ? "DONE,DONE_DEGRADED"
      : filter === "fail"
      ? "FAILED,OVERLIMIT,QUALITY_ERROR"
      : undefined;

  const loadTasks = useCallback(async () => {
    try {
      const res = await api.getTasks(page, statusFilter);
      if (res.ok) {
        setData(await res.json());
      } else if (res.status === 401) {
        router.push("/login");
      }
    } catch {
      // network error
    } finally {
      setLoading(false);
    }
  }, [page, statusFilter, router]);

  useEffect(() => {
    loadTasks();
    const interval = setInterval(loadTasks, 10000);
    return () => clearInterval(interval);
  }, [loadTasks]);

  useEffect(() => {
    let cancelled = false;
    async function loadThroughput() {
      try {
        const res = await api.getThroughput();
        if (res.ok && !cancelled) {
          setThroughputData(await res.json());
        }
      } catch { /* handled by session modal */ }
    }
    loadThroughput();
    const interval = setInterval(loadThroughput, 60_000);
    return () => { cancelled = true; clearInterval(interval); };
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function loadStatusCounts() {
      try {
        const res = await api.getStatusCounts();
        if (res.ok && !cancelled) {
          setStatusCounts(await res.json());
        }
      } catch { /* handled by session modal */ }
    }
    loadStatusCounts();
    const interval = setInterval(loadStatusCounts, 10_000);
    return () => { cancelled = true; clearInterval(interval); };
  }, []);

  const tasks = data?.tasks ?? [];

  // KPI 全量真值来自 /stats/status-counts（不受筛选/分页影响）；统计接口未到位时回退为 0。
  const allCounts = {
    total: statusCounts?.total ?? 0,
    running: statusCounts?.running ?? 0,
    done: statusCounts?.done ?? 0,
    fail: statusCounts?.failed ?? 0,
  };

  const filtered =
    search.trim()
      ? tasks.filter(
          (t) =>
            t.id.toLowerCase().includes(search.toLowerCase()) ||
            (t.file_name || "").toLowerCase().includes(search.toLowerCase()) ||
            (t.file_hash || "").toLowerCase().includes(search.toLowerCase())
        )
      : tasks;

  const throughput = throughputData?.buckets ?? new Array(15).fill(0);
  const throughputMax = Math.max(1, ...throughput);
  const throughputLabels = (() => {
    if (!throughputData) return { start: "—", mid: "—", end: "—" };
    const end = new Date(throughputData.window_end);
    const start = new Date(throughputData.window_start);
    const mid = new Date((end.getTime() + start.getTime()) / 2);
    const fmt = (d: Date) =>
      `${String(d.getHours()).padStart(2, "0")}:00`;
    return { start: fmt(start), mid: fmt(mid), end: fmt(end) };
  })();

  function handleLogout() {
    localStorage.removeItem("token");
    window.location.href = "/login";
  }

  return (
    <AppShell
      crumbs={[{ label: "任务总览" }]}
      taskCount={statusCounts?.total}
      runningCount={statusCounts?.running}
      doneCount={statusCounts?.done}
    >
      <div style={{ padding: 22, display: "flex", flexDirection: "column", gap: 18 }}>
        {/* Header */}
        <div style={{ display: "flex", alignItems: "flex-end", gap: 16 }}>
          <div>
            <div
              className="mono"
              style={{
                fontSize: 10.5,
                letterSpacing: "0.12em",
                color: "var(--fg-mute)",
                textTransform: "uppercase",
              }}
            >
              工作台 / 任务总览
            </div>
            <h1 style={{ margin: "4px 0 0", fontSize: 22, fontWeight: 600, letterSpacing: "-0.01em" }}>
              任务总览
            </h1>
            <div style={{ color: "var(--fg-mute)", fontSize: 12, marginTop: 2 }}>
              Novel outline generation pipeline · 自动轮询 10s
            </div>
          </div>
          <div style={{ flex: 1 }} />
          <Link href="/tasks/new" className="btn primary">+ 上传小说</Link>
          <button className="btn" onClick={handleLogout}>退出</button>
        </div>

        {/* KPIs + throughput */}
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr 1fr 1.4fr", gap: 12 }}>
          <Kpi label="总任务" value={statusCounts?.total ?? "—"} sub="全部任务" tone="neutral" />
          <Kpi label="处理中" value={allCounts.running} sub="含排队" tone="active" />
          <Kpi label="完成" value={allCounts.done} sub="含降级" tone="success" />
          <Kpi label="异常" value={allCounts.fail} sub="需处理" tone="danger" />
          <div className="card" style={{ padding: 12 }}>
            <div
              className="mono"
              style={{
                fontSize: 10,
                letterSpacing: "0.1em",
                color: "var(--fg-mute)",
                textTransform: "uppercase",
                display: "flex",
                justifyContent: "space-between",
              }}
            >
              <span>吞吐 · 近 15 小时</span>
              <span>
                今日 {throughputData?.today_total ?? 0} · 本小时 {throughputData?.current_hour_total ?? 0}
              </span>
            </div>
            <div style={{ display: "flex", alignItems: "flex-end", gap: 2, height: 42, marginTop: 8 }}>
              {throughput.map((v, i) => {
                const isLast = i === throughput.length - 1;
                return (
                  <div
                    key={i}
                    title={`${throughput[i]} 个任务`}
                    style={{
                      flex: 1,
                      height: `${Math.max(4, (v / throughputMax) * 100)}%`,
                      background: isLast ? "var(--accent)" : v > 0 ? "var(--fg-soft)" : "var(--line)",
                      borderRadius: 1,
                    }}
                  />
                );
              })}
            </div>
            <div
              className="mono"
              style={{ fontSize: 9.5, color: "var(--fg-dim)", display: "flex", justifyContent: "space-between", marginTop: 3 }}
            >
              <span>{throughputLabels.start}</span>
              <span>{throughputLabels.mid}</span>
              <span>{throughputLabels.end}</span>
            </div>
          </div>
        </div>

        {/* Filter tabs */}
        <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
          <div
            style={{
              display: "flex",
              gap: 2,
              background: "var(--bg-elev)",
              border: "1px solid var(--line)",
              borderRadius: 4,
              padding: 2,
            }}
          >
            {(
              [
                ["all", "全部", allCounts.total],
                ["running", "处理中", allCounts.running],
                ["done", "完成", allCounts.done],
                ["fail", "异常", allCounts.fail],
              ] as [FilterKey, string, number][]
            ).map(([k, label, n]) => (
              <button
                key={k}
                className="btn ghost sm"
                onClick={() => { setFilter(k); setPage(1); }}
                style={{
                  background: filter === k ? "var(--bg-hover)" : "transparent",
                  color: filter === k ? "var(--fg)" : "var(--fg-mute)",
                  border: "none",
                }}
              >
                {label}{" "}
                <span className="mono" style={{ color: "var(--fg-dim)", marginLeft: 4 }}>
                  {n}
                </span>
              </button>
            ))}
          </div>
          <div style={{ flex: 1 }} />
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <input
              className="input"
              placeholder="搜索 file_hash / 文件名 / task_id"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              style={{ width: 280, fontFamily: "var(--font-mono)", fontSize: 11.5 }}
            />
          </div>
        </div>

        {/* Task table */}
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
                  <th>任务 / 文件</th>
                  <th style={{ width: 140 }}>状态</th>
                  <th style={{ width: 200 }}>进度</th>
                  <th style={{ width: 110 }}>字数</th>
                  <th style={{ width: 110 }}>等级</th>
                  <th style={{ width: 140 }}>令牌</th>
                  <th style={{ width: 80 }}>标记</th>
                  <th style={{ width: 60 }}></th>
                </tr>
              </thead>
              <tbody>
                {filtered.length === 0 && (
                  <tr>
                    <td
                      colSpan={8}
                      style={{ textAlign: "center", padding: 40, color: "var(--fg-mute)" }}
                    >
                      暂无任务
                    </td>
                  </tr>
                )}
                {filtered.map((t) => {
                  const progress = getProgress(t.status);
                  const barTone = getBarTone(t.status);
                  const tokenPct =
                    t.tokens_used != null && t.tokens_cap != null && t.tokens_cap > 0
                      ? t.tokens_used / t.tokens_cap
                      : null;

                  return (
                    <tr key={t.id} onClick={() => router.push(`/tasks/${t.id}`)}>
                      <td>
                        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                          <div>
                            <div style={{ color: "var(--fg)", fontWeight: 500 }}>
                              {t.file_name || "untitled"}
                            </div>
                            <div
                              className="mono"
                              style={{ fontSize: 10.5, color: "var(--fg-dim)", marginTop: 2 }}
                            >
                              {t.id.slice(0, 16)}
                              {t.file_hash ? ` · sha:${t.file_hash.slice(0, 8)}` : ""}
                              {` · run ${t.run_no}`}
                            </div>
                          </div>
                        </div>
                      </td>
                      <td>
                        <StatusPill status={t.status} />
                      </td>
                      <td>
                        <div className={`bar ${barTone}`} style={{ width: 140 }}>
                          <span style={{ width: `${progress * 100}%` }} />
                        </div>
                        <div
                          className="mono"
                          style={{ fontSize: 10.5, color: "var(--fg-mute)", marginTop: 4 }}
                        >
                          {t.status}
                        </div>
                      </td>
                      <td className="num">
                        {fmtWords(t.word_count)}
                      </td>
                      <td>
                        <span className="pill neutral" style={{ textTransform: "uppercase" }}>
                          {t.tier || "—"}
                        </span>
                      </td>
                      <td>
                        {tokenPct != null ? (
                          <>
                            <div className="mono num" style={{ fontSize: 11.5 }}>
                              {fmtNum(t.tokens_used)} / {fmtNum(t.tokens_cap)}
                            </div>
                            <div
                              className={`bar ${tokenPct > 0.95 ? "danger" : tokenPct > 0.7 ? "warn" : "ok"}`}
                              style={{ marginTop: 4, width: 120 }}
                            >
                              <span style={{ width: `${Math.min(100, tokenPct * 100)}%` }} />
                            </div>
                          </>
                        ) : t.tokens_used != null && t.tokens_used > 0 ? (
                          <div className="mono num" style={{ fontSize: 11.5 }}>
                            {fmtNum(t.tokens_used)}
                          </div>
                        ) : (
                          <span className="mono" style={{ color: "var(--fg-dim)" }}>—</span>
                        )}
                      </td>
                      <td>
                        {t.flagged_count && t.flagged_count > 0 ? (
                          <span className="pill warn">{t.flagged_count}</span>
                        ) : (
                          <span style={{ color: "var(--fg-dim)" }} className="mono">—</span>
                        )}
                      </td>
                      <td style={{ color: "var(--fg-mute)", textAlign: "right" }}>
                        <span className="mono" style={{ opacity: 0.6 }}>→</span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>

        {/* Pagination */}
        {data && data.total > data.page_size && (
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <span className="mono" style={{ fontSize: 11, color: "var(--fg-mute)" }}>
              第 {data.page} / {Math.ceil(data.total / data.page_size)} 页 · 共 {data.total} 条
            </span>
            <div style={{ display: "flex", gap: 8 }}>
              <button
                className="btn sm"
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                disabled={page === 1}
              >
                ← 上一页
              </button>
              <button
                className="btn sm"
                onClick={() => setPage((p) => p + 1)}
                disabled={page >= Math.ceil(data.total / data.page_size)}
              >
                下一页 →
              </button>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
