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
  output_word_count: number | null;
  tier: string | null;
  run_no: number;
  tokens_used: number | null;
  tokens_cap: number | null;
  flagged_count: number | null;
  created_at: string;
  updated_at: string;
  failed_at_stage: string | null;
  auto_retry_count: number;
  next_auto_retry_at: string | null;
}

const MAX_AUTO_RETRIES = 3;

function fmtRelativeFuture(iso: string | null | undefined): string {
  if (!iso) return "";
  const tagged = /[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + "Z";
  const t = new Date(tagged).getTime();
  if (isNaN(t)) return "";
  const diff = Math.round((t - Date.now()) / 1000);
  if (diff <= 0) return "即将重试";
  if (diff < 60) return `${diff}s 后`;
  const min = Math.round(diff / 60);
  return `${min}min 后`;
}

// Tasks in a running status whose row hasn't moved for this many ms are
// considered stalled ("暂停") — workers normally touch the row on every
// stage/group transition.
const PAUSED_STALE_MS = 120_000;

function isStalled(updatedAt: string | null | undefined): boolean {
  if (!updatedAt) return false;
  const iso = /[zZ]|[+-]\d\d:?\d\d$/.test(updatedAt) ? updatedAt : updatedAt + "Z";
  const t = new Date(iso).getTime();
  if (isNaN(t)) return false;
  return Date.now() - t > PAUSED_STALE_MS;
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

function fmtDateTime(s: string | null | undefined): { date: string; time: string } {
  if (!s) return { date: "—", time: "" };
  // Backend stores naive UTC; tag as Z so the browser converts to local.
  const iso = /[zZ]|[+-]\d\d:?\d\d$/.test(s) ? s : s + "Z";
  const d = new Date(iso);
  if (isNaN(d.getTime())) return { date: "—", time: "" };
  const pad = (n: number) => String(n).padStart(2, "0");
  return {
    date: `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`,
    time: `${pad(d.getHours())}:${pad(d.getMinutes())}`,
  };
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

const DONE_STATUSES = new Set(["DONE", "DONE_DEGRADED"]);
const RETRYABLE_STATUSES = new Set([
  "UPLOADED",
  "PROCESSING_B",
  "PROCESSING_C",
  "PROCESSING_D",
  "PROCESSING_E",
  "PROCESSING_F",
  "FAILED",
  "OVERLIMIT",
  "QUALITY_ERROR",
]);
const FAILED_STATUSES = new Set(["FAILED", "OVERLIMIT", "QUALITY_ERROR"]);
const MAX_BULK = 50;

export default function DashboardPage() {
  const router = useRouter();
  const [data, setData] = useState<TasksResponse | null>(null);
  const [throughputData, setThroughputData] = useState<Throughput | null>(null);
  const [statusCounts, setStatusCounts] = useState<StatusCounts | null>(null);
  const [page, setPage] = useState(1);
  const [filter, setFilter] = useState<FilterKey>("all");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [bulkBusy, setBulkBusy] = useState(false);
  const [bulkError, setBulkError] = useState<string | null>(null);
  const [retryingId, setRetryingId] = useState<string | null>(null);
  const [retryError, setRetryError] = useState<string | null>(null);
  const [retrySuccess, setRetrySuccess] = useState<string | null>(null);
  const [unhealthyModels, setUnhealthyModels] = useState<string[] | null>(null);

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
    // Only admins can read /admin/model-health; non-admins will just get 403
    // and we silently leave the banner hidden.
    let cancelled = false;
    async function loadHealth() {
      try {
        const res = await api.getModelHealth();
        if (!res.ok || cancelled) return;
        const rows: Array<{ model_name: string; is_ok: boolean }> =
          await res.json();
        setUnhealthyModels(
          rows.filter((r) => !r.is_ok).map((r) => r.model_name),
        );
      } catch { /* silent */ }
    }
    loadHealth();
    const interval = setInterval(loadHealth, 60_000);
    return () => { cancelled = true; clearInterval(interval); };
  }, []);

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

  const downloadableOnPage = filtered.filter((t) => DONE_STATUSES.has(t.status));
  const allSelectedOnPage =
    downloadableOnPage.length > 0 &&
    downloadableOnPage.every((t) => selected.has(t.id));

  function toggleOne(id: string) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
    setBulkError(null);
  }

  function togglePage() {
    setSelected((prev) => {
      const next = new Set(prev);
      if (allSelectedOnPage) {
        downloadableOnPage.forEach((t) => next.delete(t.id));
      } else {
        downloadableOnPage.forEach((t) => next.add(t.id));
      }
      return next;
    });
    setBulkError(null);
  }

  function clearSelection() {
    setSelected(new Set());
    setBulkError(null);
  }

  async function handleRetry(taskId: string) {
    if (retryingId) return;
    setRetryingId(taskId);
    setRetryError(null);
    setRetrySuccess(null);
    try {
      const res = await api.retryTask(taskId);
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        setRetryError(body?.detail || `重试失败（${res.status}）`);
        return;
      }
      const body: {
        mode?: string;
        published_stage?: string;
        run_no?: number;
        status?: string;
      } = await res.json().catch(() => ({}));
      // Surface explicit feedback — a "resume" on an already-running task
      // leaves status unchanged, so without this banner the user can't tell
      // the click did anything.
      const shortId = taskId.slice(0, 8);
      const stage = body.published_stage || "?";
      const msg =
        body.mode === "restart"
          ? `任务 ${shortId} 已从头重启（run_no=${body.run_no ?? "?"}），已发布 Stage ${stage}。`
          : `任务 ${shortId} 已重新触发 Stage ${stage}。若 worker 已在处理，系统会自动合并，不会重复生成。`;
      setRetrySuccess(msg);
      // Reload tasks so the updated status / run_no shows up immediately.
      await loadTasks();
    } catch {
      setRetryError("重试失败：网络错误");
    } finally {
      setRetryingId(null);
    }
  }

  async function handleBulkDownload() {
    if (selected.size === 0 || bulkBusy) return;
    if (selected.size > MAX_BULK) {
      setBulkError(`一次最多下载 ${MAX_BULK} 个任务`);
      return;
    }
    setBulkBusy(true);
    setBulkError(null);
    try {
      const res = await api.bulkDownloadTasks(Array.from(selected));
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        setBulkError(body?.detail || `下载失败（${res.status}）`);
        return;
      }
      const blob = await res.blob();
      const disposition = res.headers.get("content-disposition") || "";
      const utf8Match = disposition.match(/filename\*=UTF-8''([^;]+)/i);
      const asciiMatch = disposition.match(/filename="([^"]+)"/i);
      const fallback = `novel-analyzer_${new Date()
        .toISOString()
        .replace(/[-:T]/g, "")
        .slice(0, 15)}.zip`;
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
      clearSelection();
    } catch {
      setBulkError("下载失败：网络错误");
    } finally {
      setBulkBusy(false);
    }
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

        {selected.size > 0 && (
          <div
            className="card"
            style={{
              padding: "10px 14px",
              display: "flex",
              alignItems: "center",
              gap: 12,
              borderColor: "var(--accent)",
            }}
          >
            <span className="mono" style={{ fontSize: 12, color: "var(--fg)" }}>
              已选 {selected.size} / {MAX_BULK} 个任务
            </span>
            {bulkError && (
              <span style={{ fontSize: 12, color: "var(--danger, #b00020)" }}>
                {bulkError}
              </span>
            )}
            <div style={{ flex: 1 }} />
            <button
              className="btn sm"
              onClick={clearSelection}
              disabled={bulkBusy}
            >
              清空
            </button>
            <button
              className="btn primary sm"
              onClick={handleBulkDownload}
              disabled={bulkBusy || selected.size > MAX_BULK}
            >
              {bulkBusy ? "打包中…" : `批量下载 ZIP (${selected.size})`}
            </button>
          </div>
        )}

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

        {unhealthyModels && unhealthyModels.length > 0 && (
          <div
            className="card"
            style={{
              padding: "10px 12px",
              borderColor: "color-mix(in oklch, var(--danger) 50%, var(--line))",
              background: "color-mix(in oklch, var(--danger) 6%, var(--bg))",
              color: "var(--fg)",
              fontSize: 12,
              display: "flex",
              alignItems: "center",
              gap: 10,
            }}
          >
            <span style={{ color: "var(--danger)", fontWeight: 500 }}>
              ⚠ {unhealthyModels.length} 个模型异常
            </span>
            <span className="mono" style={{ color: "var(--fg-mute)", fontSize: 11 }}>
              {unhealthyModels.join(" · ")}
            </span>
            <div style={{ flex: 1 }} />
            <Link href="/admin/model-plans" className="btn sm">
              前往模型方案
            </Link>
          </div>
        )}

        {retryError && (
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
            <span style={{ flex: 1 }}>{retryError}</span>
            <button className="btn sm ghost" onClick={() => setRetryError(null)}>
              关闭
            </button>
          </div>
        )}

        {retrySuccess && (
          <div
            className="card"
            style={{
              padding: "8px 12px",
              borderColor: "color-mix(in oklch, #22c55e 55%, var(--line))",
              background: "color-mix(in oklch, #22c55e 6%, var(--bg))",
              color: "var(--fg)",
              fontSize: 12,
              display: "flex",
              alignItems: "center",
              gap: 8,
            }}
          >
            <span style={{ color: "#16a34a", fontWeight: 500 }}>✓</span>
            <span style={{ flex: 1 }}>{retrySuccess}</span>
            <button className="btn sm ghost" onClick={() => setRetrySuccess(null)}>
              关闭
            </button>
          </div>
        )}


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
                  <th style={{ width: 36, textAlign: "center" }}>
                    <input
                      type="checkbox"
                      aria-label="选择本页所有完成任务"
                      checked={allSelectedOnPage}
                      disabled={downloadableOnPage.length === 0}
                      onChange={togglePage}
                      onClick={(e) => e.stopPropagation()}
                    />
                  </th>
                  <th>任务 / 文件</th>
                  <th style={{ width: 140 }}>状态</th>
                  <th style={{ width: 200 }}>进度</th>
                  <th style={{ width: 100 }}>原文字数</th>
                  <th style={{ width: 100 }}>生成字数</th>
                  <th style={{ width: 90 }}>等级</th>
                  <th style={{ width: 140 }}>令牌</th>
                  <th style={{ width: 80 }}>标记</th>
                  <th style={{ width: 130 }}>创建时间</th>
                  <th style={{ width: 90 }}></th>
                </tr>
              </thead>
              <tbody>
                {filtered.length === 0 && (
                  <tr>
                    <td
                      colSpan={11}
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

                  const downloadable = DONE_STATUSES.has(t.status);
                  const checked = selected.has(t.id);
                  return (
                    <tr key={t.id} onClick={() => router.push(`/tasks/${t.id}`)}>
                      <td
                        style={{ textAlign: "center" }}
                        onClick={(e) => e.stopPropagation()}
                      >
                        <input
                          type="checkbox"
                          aria-label={`选择任务 ${t.file_name || t.id}`}
                          checked={checked}
                          disabled={!downloadable}
                          title={downloadable ? "" : "仅完成任务可批量下载"}
                          onChange={() => toggleOne(t.id)}
                        />
                      </td>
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
                      <td className="num">
                        {t.output_word_count != null ? (
                          <span className="mono" style={{ color: DONE_STATUSES.has(t.status) ? "var(--fg)" : "var(--fg-mute)" }}>
                            {fmtWords(t.output_word_count)}
                          </span>
                        ) : (
                          <span className="mono" style={{ color: "var(--fg-dim)" }}>—</span>
                        )}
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
                      <td>
                        {(() => {
                          const dt = fmtDateTime(t.created_at);
                          return (
                            <div className="mono" style={{ fontSize: 11.5, color: "var(--fg)" }}>
                              <div>{dt.date}</div>
                              <div style={{ fontSize: 10.5, color: "var(--fg-dim)" }}>{dt.time}</div>
                            </div>
                          );
                        })()}
                      </td>
                      <td
                        style={{ textAlign: "right", color: "var(--fg-mute)" }}
                        onClick={(e) => e.stopPropagation()}
                      >
                        <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "flex-end" }}>
                          {RETRYABLE_STATUSES.has(t.status) ? (() => {
                          const isFailed = FAILED_STATUSES.has(t.status);
                          const stalled = isStalled(t.updated_at);
                          const pendingAuto = isFailed && !!t.next_auto_retry_at;
                          const clickable =
                            retryingId !== t.id && (isFailed || stalled);
                          return (
                            <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 2 }}>
                              <button
                                className="btn sm"
                                onClick={() => handleRetry(t.id)}
                                disabled={!clickable}
                                title={
                                  isFailed
                                    ? pendingAuto
                                      ? `将自动重试（${fmtRelativeFuture(t.next_auto_retry_at)}，第 ${t.auto_retry_count + 1}/${MAX_AUTO_RETRIES} 次），也可立即手动继续`
                                      : "从上次失败阶段继续（不删除已生成数据）"
                                    : stalled
                                    ? "重新触发当前阶段（不删除已生成数据）"
                                    : "任务正在处理中，无需继续"
                                }
                              >
                                {retryingId === t.id
                                  ? "提交中…"
                                  : isFailed
                                  ? "继续"
                                  : "继续"}
                              </button>
                              {isFailed && (
                                pendingAuto ? (
                                  <span className="mono" style={{ fontSize: 10.5, color: "var(--fg-mute)" }}>
                                    自动重试 {fmtRelativeFuture(t.next_auto_retry_at)} ({t.auto_retry_count + 1}/{MAX_AUTO_RETRIES})
                                  </span>
                                ) : t.auto_retry_count >= MAX_AUTO_RETRIES ? (
                                  <span className="mono" style={{ fontSize: 10.5, color: "var(--fg-dim)" }}>
                                    自动重试已耗尽
                                  </span>
                                ) : null
                              )}
                            </div>
                          );
                        })() : (
                          <span className="mono" style={{ opacity: 0.6 }}>→</span>
                        )}
                        </div>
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
