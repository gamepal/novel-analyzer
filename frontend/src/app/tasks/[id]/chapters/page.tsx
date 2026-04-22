"use client";
import { useEffect, useState, useMemo } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import AppShell from "@/components/AppShell";

interface Chapter {
  chapter: number;
  title: string | null;
  word_count: number | null;
  status: string;
  flag_reason: string[];
  is_active: boolean;
  version: number;
}

type FilterKey = "all" | "flagged" | "done" | "pending";

function getChapterDot(status: string): string {
  if (status === "ADOPTED" || status === "done") return "var(--ok)";
  if (status === "FLAGGED" || status === "flagged") return "var(--warn)";
  if (status === "FAILED") return "var(--danger)";
  if (status === "PENDING" || status === "pending") return "var(--fg-dim)";
  return "var(--accent)";
}

function normalizeStatus(status: string): string {
  return status.toLowerCase();
}

interface ActiveVersion {
  version: number;
  content: string;
  word_count: number | null;
  flag_reason: string[];
  is_active: boolean;
  status: string;
  created_at: string;
}

export default function ChaptersPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [chapters, setChapters] = useState<Chapter[]>([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState<FilterKey>("all");
  const [selectedCh, setSelectedCh] = useState<number | null>(null);
  const [versions, setVersions] = useState<ActiveVersion[]>([]);
  const [selectedVer, setSelectedVer] = useState<number | null>(null);
  const [contentLoading, setContentLoading] = useState(false);
  const [contentError, setContentError] = useState("");
  const [regenOpen, setRegenOpen] = useState(false);
  const [regenPrompt, setRegenPrompt] = useState("");
  const [regenIntensity, setRegenIntensity] = useState<10 | 30 | 50>(30);
  const [regenLoading, setRegenLoading] = useState(false);
  const [regenError, setRegenError] = useState("");
  const [regenNotice, setRegenNotice] = useState("");
  const [adopting, setAdopting] = useState(false);

  useEffect(() => {
    api.getChapters(id).then(async (res) => {
      if (res.ok) {
        const data = await res.json();
        const chs: Chapter[] = Array.isArray(data) ? data : data.items ?? [];
        setChapters(chs);
        if (chs.length > 0) setSelectedCh(chs[0].chapter);
      } else if (res.status === 401) {
        router.push("/login");
      }
      setLoading(false);
    });
  }, [id, router]);

  useEffect(() => {
    if (selectedCh == null) return;
    let cancelled = false;
    setContentLoading(true);
    setContentError("");
    setVersions([]);
    setSelectedVer(null);
    setRegenOpen(false);
    setRegenPrompt("");
    setRegenError("");
    setRegenNotice("");
    api.getVersions(id, selectedCh).then(async (res) => {
      if (cancelled) return;
      if (res.ok) {
        const data: ActiveVersion[] = await res.json();
        setVersions(data);
        const active = data.find((v) => v.is_active) ?? data[data.length - 1] ?? null;
        setSelectedVer(active?.version ?? null);
      } else {
        setContentError(`加载失败 (HTTP ${res.status})`);
      }
      setContentLoading(false);
    }).catch(() => {
      if (!cancelled) {
        setContentError("网络错误");
        setContentLoading(false);
      }
    });
    return () => { cancelled = true; };
  }, [id, selectedCh]);

  const activeVersion = useMemo(
    () => versions.find((v) => v.version === selectedVer) ?? null,
    [versions, selectedVer]
  );

  async function refreshChapterSummary(chapter: number) {
    const res = await api.getChapters(id);
    if (res.ok) {
      const data = await res.json();
      const chs: Chapter[] = Array.isArray(data) ? data : data.items ?? [];
      setChapters(chs);
    }
    void chapter;
  }

  async function handleRegenerate() {
    if (selectedCh == null) return;
    setRegenLoading(true);
    setRegenError("");
    setRegenNotice("");
    try {
      const res = await api.regenerateChapter(
        id,
        selectedCh,
        regenPrompt.trim(),
        regenIntensity,
      );
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        setRegenError(data.detail || `请求失败 (HTTP ${res.status})`);
        return;
      }
      const newVer: ActiveVersion = await res.json();
      setVersions((prev) => [...prev, newVer]);
      setSelectedVer(newVer.version);
      setRegenNotice(
        `v${newVer.version} 已生成 · 改写幅度 ${regenIntensity}% · ${newVer.word_count ?? 0}字 · 状态 ${newVer.status}`,
      );
      setRegenPrompt("");
      setRegenOpen(false);
    } catch {
      setRegenError("网络错误");
    } finally {
      setRegenLoading(false);
    }
  }

  async function handleAdopt(version: number) {
    if (selectedCh == null) return;
    setAdopting(true);
    try {
      const res = await api.adoptVersion(id, selectedCh, version);
      if (res.ok) {
        setVersions((prev) => prev.map((v) => ({ ...v, is_active: v.version === version })));
        setRegenNotice(`v${version} 已采用为 is_active`);
        await refreshChapterSummary(selectedCh);
      } else {
        setRegenError("采用失败");
      }
    } finally {
      setAdopting(false);
    }
  }

  const stats = useMemo(() => ({
    done: chapters.filter((c) => c.status === "ADOPTED" || normalizeStatus(c.status) === "done").length,
    flagged: chapters.filter((c) => c.status === "FLAGGED" || normalizeStatus(c.status) === "flagged").length,
    pending: chapters.filter((c) => c.status === "PENDING" || normalizeStatus(c.status) === "pending").length,
  }), [chapters]);

  const filtered = useMemo(() => {
    if (filter === "flagged") return chapters.filter((c) => c.status === "FLAGGED" || normalizeStatus(c.status) === "flagged");
    if (filter === "done") return chapters.filter((c) => c.status === "ADOPTED" || normalizeStatus(c.status) === "done");
    if (filter === "pending") return chapters.filter((c) => c.status === "PENDING" || normalizeStatus(c.status) === "pending");
    return chapters;
  }, [filter, chapters]);

  const cur = selectedCh != null ? chapters.find((c) => c.chapter === selectedCh) : null;

  if (loading) {
    return (
      <AppShell crumbs={[{ label: "任务总览", href: "/dashboard" }, { label: "任务详情", href: `/tasks/${id}` }, { label: "章节列表" }]}>
        <div style={{ padding: 40, textAlign: "center", color: "var(--fg-mute)", fontFamily: "var(--font-mono)", fontSize: 12 }}>
          加载中…
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell
      crumbs={[
        { label: "任务总览", href: "/dashboard" },
        { label: "任务详情", href: `/tasks/${id}` },
        { label: "章节列表" },
      ]}
    >
      <div style={{ padding: 22, display: "flex", flexDirection: "column", gap: 16 }}>
        {/* Header */}
        <div style={{ display: "flex", alignItems: "flex-start", gap: 14 }}>
          <Link href={`/tasks/${id}`} className="btn ghost">
            <span className="mono">←</span> 返回任务
          </Link>
          <div>
            <div
              className="mono"
              style={{ fontSize: 10.5, letterSpacing: "0.12em", color: "var(--fg-mute)", textTransform: "uppercase" }}
            >
              任务 · {id.slice(0, 16)} / 章节审核
            </div>
            <h1 style={{ margin: "4px 0 0", fontSize: 22, fontWeight: 600 }}>章节审核</h1>
            <div className="mono" style={{ fontSize: 11, color: "var(--fg-dim)", marginTop: 4 }}>
              {chapters.length} 章 · is_active 版本锁定 · 采用 / 回滚写入 audit_logs
            </div>
          </div>
          <div style={{ flex: 1 }} />
          <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
            <span className="pill success" style={{ fontSize: 10.5 }}>
              <span className="dot" />{stats.done} 已完成
            </span>
            <span className="pill warn" style={{ fontSize: 10.5 }}>
              <span className="dot" />{stats.flagged} 已标记
            </span>
            <span className="pill neutral" style={{ fontSize: 10.5 }}>
              <span className="dot" />{stats.pending} 待处理
            </span>
          </div>
        </div>

        {/* Filter bar */}
        <div style={{ display: "flex", gap: 14, alignItems: "center" }}>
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
                ["all", `全部 ${chapters.length}`],
                ["flagged", "已标记"],
                ["done", "已完成"],
                ["pending", "待处理"],
              ] as [FilterKey, string][]
            ).map(([k, l]) => (
              <button
                key={k}
                className="btn ghost sm"
                onClick={() => setFilter(k)}
                style={{
                  background: filter === k ? "var(--bg-hover)" : "transparent",
                  color: filter === k ? "var(--fg)" : "var(--fg-mute)",
                  border: "none",
                }}
              >
                {l}
              </button>
            ))}
          </div>
          <div style={{ flex: 1 }} />
          <span className="mono" style={{ fontSize: 11, color: "var(--fg-dim)" }}>
            共显示 {filtered.length} 章
          </span>
        </div>

        {/* 2-col layout */}
        <div style={{ display: "grid", gridTemplateColumns: "300px 1fr", gap: 16, alignItems: "start" }}>
          {/* Left: chapter list */}
          <div
            className="card"
            style={{ overflow: "hidden", maxHeight: "70vh", display: "flex", flexDirection: "column" }}
          >
            <div className="card-h">
              <span className="t">章节列表 · {filtered.length}</span>
            </div>
            <div style={{ overflow: "auto", flex: 1 }}>
              {filtered.length === 0 && (
                <div
                  style={{ padding: 20, textAlign: "center", color: "var(--fg-mute)", fontSize: 12 }}
                >
                  暂无章节。
                </div>
              )}
              {filtered.map((c) => {
                const dotColor = getChapterDot(c.status);
                const isSelected = c.chapter === selectedCh;
                return (
                  <div
                    key={c.chapter}
                    onClick={() => setSelectedCh(c.chapter)}
                    style={{
                      display: "grid",
                      gridTemplateColumns: "14px 36px 1fr auto",
                      gap: 10,
                      padding: "8px 14px",
                      borderBottom: "1px solid var(--line-soft)",
                      cursor: "pointer",
                      background: isSelected ? "var(--bg-elev2)" : "transparent",
                      alignItems: "center",
                    }}
                  >
                    <span
                      style={{
                        width: 6,
                        height: 6,
                        borderRadius: "50%",
                        background: dotColor,
                        display: "inline-block",
                      }}
                    />
                    <span
                      className="mono tnum"
                      style={{ fontSize: 11, color: "var(--fg-mute)" }}
                    >
                      {String(c.chapter).padStart(2, "0")}
                    </span>
                    <div style={{ minWidth: 0 }}>
                      <div
                        style={{
                          fontSize: 12.5,
                          color: "var(--fg)",
                          whiteSpace: "nowrap",
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                        }}
                      >
                        {c.title || `第 ${c.chapter} 章`}
                      </div>
                      <div
                        className="mono"
                        style={{ fontSize: 10, color: "var(--fg-dim)", marginTop: 1 }}
                      >
                        {c.word_count != null ? `${c.word_count}字` : ""}
                        {c.flag_reason.length > 0 ? " · " + c.flag_reason[0] : ""}
                      </div>
                    </div>
                    {c.flag_reason.length > 0 && (
                      <span className="pill warn" style={{ fontSize: 9.5, padding: "1px 5px" }}>
                        标记
                      </span>
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          {/* Right: content reader */}
          {cur ? (
            <div className="card" style={{ display: "flex", flexDirection: "column", maxHeight: "70vh" }}>
              <div className="card-h">
                <span className="t">
                  第 {String(cur.chapter).padStart(2, "0")} 章 · {cur.title || "无标题"}
                </span>
                <div className="spacer" />
                {activeVersion && (
                  <span
                    className="mono tnum"
                    style={{ fontSize: 10.5, color: "var(--fg-mute)" }}
                  >
                    {activeVersion.word_count ?? 0}字 · v{activeVersion.version}
                    {activeVersion.is_active ? " · is_active" : ""}
                  </span>
                )}
                <span
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    gap: 5,
                    marginLeft: 10,
                  }}
                >
                  <span
                    style={{
                      width: 6,
                      height: 6,
                      borderRadius: "50%",
                      background: getChapterDot(cur.status),
                      display: "inline-block",
                    }}
                  />
                  <span className="mono" style={{ fontSize: 10.5, color: "var(--fg-mute)" }}>
                    {cur.status}
                  </span>
                </span>
                <button
                  className="btn primary sm"
                  onClick={() => {
                    setRegenOpen((v) => !v);
                    setRegenError("");
                    setRegenNotice("");
                  }}
                  disabled={regenLoading}
                  style={{ marginLeft: 12 }}
                >
                  {regenOpen ? "✕ 取消" : "↻ 重新生成"}
                </button>
              </div>

              {/* Version switcher (only when >1) */}
              {versions.length > 1 && (
                <div
                  style={{
                    padding: "6px 14px",
                    borderBottom: "1px solid var(--line-soft)",
                    display: "flex",
                    alignItems: "center",
                    gap: 8,
                    flexWrap: "wrap",
                  }}
                >
                  <span className="mono" style={{ fontSize: 10.5, color: "var(--fg-mute)" }}>
                    版本
                  </span>
                  {versions.map((v) => (
                    <button
                      key={v.version}
                      className="btn ghost sm"
                      onClick={() => setSelectedVer(v.version)}
                      style={{
                        background: v.version === selectedVer ? "var(--bg-hover)" : "transparent",
                        color: v.version === selectedVer ? "var(--fg)" : "var(--fg-mute)",
                        border: v.version === selectedVer ? "1px solid var(--line)" : "1px solid transparent",
                      }}
                    >
                      v{v.version}
                      {v.is_active && <span style={{ color: "var(--ok)", marginLeft: 4 }}>·active</span>}
                    </button>
                  ))}
                </div>
              )}

              {activeVersion && activeVersion.flag_reason.length > 0 && (
                <div
                  style={{
                    padding: "8px 14px",
                    borderBottom: "1px solid var(--line)",
                    display: "flex",
                    flexWrap: "wrap",
                    gap: 6,
                    background: "color-mix(in oklch, var(--warn) 5%, var(--bg))",
                  }}
                >
                  {activeVersion.flag_reason.map((f) => (
                    <span key={f} className="pill warn" style={{ fontSize: 10 }}>
                      {f}
                    </span>
                  ))}
                </div>
              )}

              <div
                style={{
                  padding: "16px 18px",
                  fontSize: 13.5,
                  lineHeight: 1.85,
                  color: "var(--fg)",
                  overflow: "auto",
                  flex: 1,
                  whiteSpace: "pre-wrap",
                }}
              >
                {contentLoading && (
                  <div
                    style={{
                      color: "var(--fg-mute)",
                      fontFamily: "var(--font-mono)",
                      fontSize: 12,
                    }}
                  >
                    加载中…
                  </div>
                )}
                {contentError && (
                  <div className="pill danger" style={{ padding: "6px 10px", fontSize: 11 }}>
                    {contentError}
                  </div>
                )}
                {!contentLoading && !contentError && (activeVersion?.content || "（内容为空）")}
              </div>

              {/* Action bar: adopt + status pills */}
              {activeVersion && (
                <div
                  style={{
                    borderTop: "1px solid var(--line)",
                    padding: "10px 14px",
                    display: "flex",
                    alignItems: "center",
                    gap: 10,
                    flexWrap: "wrap",
                  }}
                >
                  {!activeVersion.is_active && (
                    <button
                      className="btn sm primary"
                      onClick={() => handleAdopt(activeVersion.version)}
                      disabled={adopting || regenLoading}
                    >
                      {adopting ? "采用中…" : `采用 v${activeVersion.version}`}
                    </button>
                  )}
                  <div style={{ flex: 1 }} />
                  {regenNotice && (
                    <span className="pill success" style={{ fontSize: 10.5 }}>
                      {regenNotice}
                    </span>
                  )}
                  {regenError && (
                    <span className="pill danger" style={{ fontSize: 10.5 }}>
                      {regenError}
                    </span>
                  )}
                </div>
              )}

              {/* Regen prompt panel */}
              {regenOpen && (
                <div
                  style={{
                    borderTop: "1px solid var(--line)",
                    padding: "12px 14px",
                    display: "flex",
                    flexDirection: "column",
                    gap: 10,
                    background: "var(--bg-elev)",
                  }}
                >
                  <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                    <label
                      className="mono"
                      style={{
                        fontSize: 10,
                        color: "var(--fg-mute)",
                        textTransform: "uppercase",
                        letterSpacing: "0.08em",
                      }}
                    >
                      改写幅度（字数区间 1000–1200 不变）
                    </label>
                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                      {([
                        [10, "10% · 轻度润色", "保留结构、动作序列、对白要点；仅调整句式与细节"],
                        [30, "30% · 中度改写", "保留 input/output_state 与核心冲突；过场与内心可重写"],
                        [50, "50% · 深度改写", "同 Beat Sheet 内重新布局场景与细节，仍以 output_state 收束"],
                      ] as [10 | 30 | 50, string, string][]).map(([val, title, hint]) => {
                        const selected = regenIntensity === val;
                        return (
                          <button
                            key={val}
                            type="button"
                            onClick={() => setRegenIntensity(val)}
                            disabled={regenLoading}
                            className="btn sm"
                            style={{
                              flex: "1 1 200px",
                              minWidth: 180,
                              display: "flex",
                              flexDirection: "column",
                              alignItems: "flex-start",
                              padding: "8px 10px",
                              gap: 2,
                              textAlign: "left",
                              borderColor: selected
                                ? "color-mix(in oklch, var(--accent) 55%, transparent)"
                                : "var(--line)",
                              background: selected
                                ? "color-mix(in oklch, var(--accent) 8%, var(--bg))"
                                : "var(--bg)",
                              color: "var(--fg)",
                            }}
                          >
                            <span style={{ fontSize: 12, fontWeight: 600 }}>{title}</span>
                            <span
                              className="mono"
                              style={{ fontSize: 10, color: "var(--fg-dim)", lineHeight: 1.4 }}
                            >
                              {hint}
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  <label
                    className="mono"
                    style={{
                      fontSize: 10,
                      color: "var(--fg-mute)",
                      textTransform: "uppercase",
                      letterSpacing: "0.08em",
                      marginTop: 4,
                    }}
                  >
                    附加提示词（可选 · 最多 500 字 · 不会突破系统红线）
                  </label>
                  <textarea
                    className="input"
                    value={regenPrompt}
                    onChange={(e) => setRegenPrompt(e.target.value.slice(0, 500))}
                    placeholder="例如：增加宋央的内心独白，强化她对顾亦深复杂情感的描写。"
                    style={{
                      width: "100%",
                      minHeight: 80,
                      resize: "vertical",
                      fontSize: 12.5,
                      lineHeight: 1.5,
                    }}
                    disabled={regenLoading}
                  />
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 10,
                    }}
                  >
                    <span
                      className="mono"
                      style={{ fontSize: 10.5, color: "var(--fg-dim)" }}
                    >
                      {regenPrompt.length}/500
                    </span>
                    <div style={{ flex: 1 }} />
                    <button
                      className="btn primary sm"
                      onClick={handleRegenerate}
                      disabled={regenLoading}
                    >
                      {regenLoading
                        ? "生成中… (~10-30s)"
                        : `提交生成 · ${regenIntensity}%`}
                    </button>
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div
              className="card"
              style={{ padding: 40, textAlign: "center", color: "var(--fg-mute)", fontSize: 12 }}
            >
              请选择一个章节查看内容
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
