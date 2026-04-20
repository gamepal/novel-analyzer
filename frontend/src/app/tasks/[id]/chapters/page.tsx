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

export default function ChaptersPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [chapters, setChapters] = useState<Chapter[]>([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState<FilterKey>("all");
  const [selectedCh, setSelectedCh] = useState<number | null>(null);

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
      <AppShell crumbs={[{ label: "Dashboard", href: "/dashboard" }, { label: "Task", href: `/tasks/${id}` }, { label: "章节审核" }]}>
        <div style={{ padding: 40, textAlign: "center", color: "var(--fg-mute)", fontFamily: "var(--font-mono)", fontSize: 12 }}>
          Loading…
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell
      crumbs={[
        { label: "Dashboard", href: "/dashboard" },
        { label: "Task", href: `/tasks/${id}` },
        { label: "章节审核" },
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
              Task · {id.slice(0, 16)} / Chapter Review
            </div>
            <h1 style={{ margin: "4px 0 0", fontSize: 22, fontWeight: 600 }}>章节审核</h1>
            <div className="mono" style={{ fontSize: 11, color: "var(--fg-dim)", marginTop: 4 }}>
              {chapters.length} 章 · is_active 版本锁定 · 采用 / 回滚写入 audit_logs
            </div>
          </div>
          <div style={{ flex: 1 }} />
          <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
            <span className="pill success" style={{ fontSize: 10.5 }}>
              <span className="dot" />{stats.done} done
            </span>
            <span className="pill warn" style={{ fontSize: 10.5 }}>
              <span className="dot" />{stats.flagged} flagged
            </span>
            <span className="pill neutral" style={{ fontSize: 10.5 }}>
              <span className="dot" />{stats.pending} pending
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
                ["flagged", "flagged"],
                ["done", "done"],
                ["pending", "pending"],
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
              <span className="t">Chapters · {filtered.length}</span>
            </div>
            <div style={{ overflow: "auto", flex: 1 }}>
              {filtered.length === 0 && (
                <div
                  style={{ padding: 20, textAlign: "center", color: "var(--fg-mute)", fontSize: 12 }}
                >
                  No chapters found.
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
                        {c.title || `Chapter ${c.chapter}`}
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
                        FLAG
                      </span>
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          {/* Right: inspector */}
          {cur ? (
            <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              {/* Chapter detail card */}
              <div className="card">
                <div className="card-h">
                  <span className="t">
                    第 {String(cur.chapter).padStart(2, "0")} 章 · {cur.title || "无标题"}
                  </span>
                  <div className="spacer" />
                  <Link
                    href={`/tasks/${id}/chapters/${cur.chapter}`}
                    className="btn sm primary"
                  >
                    打开审核 →
                  </Link>
                </div>
                <div className="card-b">
                  <dl className="kv">
                    <dt>Chapter</dt>
                    <dd className="mono tnum">{cur.chapter}</dd>
                    <dt>Title</dt>
                    <dd>{cur.title || "—"}</dd>
                    <dt>Words</dt>
                    <dd className="mono tnum">{cur.word_count != null ? cur.word_count.toLocaleString() : "—"}</dd>
                    <dt>Status</dt>
                    <dd>
                      <span
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          gap: 5,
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
                        <span className="mono" style={{ fontSize: 11 }}>{cur.status}</span>
                      </span>
                    </dd>
                    {cur.flag_reason.length > 0 && (
                      <>
                        <dt>Flags</dt>
                        <dd>
                          <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
                            {cur.flag_reason.map((f) => (
                              <span key={f} className="pill warn" style={{ fontSize: 10 }}>
                                {f}
                              </span>
                            ))}
                          </div>
                        </dd>
                      </>
                    )}
                  </dl>
                </div>
              </div>
            </div>
          ) : (
            <div
              className="card"
              style={{ padding: 40, textAlign: "center", color: "var(--fg-mute)", fontSize: 12 }}
            >
              Select a chapter to inspect
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
