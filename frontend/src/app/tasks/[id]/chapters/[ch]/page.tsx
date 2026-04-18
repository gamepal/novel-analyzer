"use client";
import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import AppShell from "@/components/AppShell";

interface Version {
  version: number;
  content: string;
  word_count: number | null;
  flags: string[];
  flag_reasons: Record<string, string>;
  is_adopted: boolean;
  created_at: string;
}

type ViewMode = "single" | "diff";

export default function ChapterDetailPage() {
  const { id, ch } = useParams<{ id: string; ch: string }>();
  const router = useRouter();
  const [versions, setVersions] = useState<Version[]>([]);
  const [selectedVersion, setSelectedVersion] = useState<number | null>(null);
  const [viewMode, setViewMode] = useState<ViewMode>("single");
  const [loading, setLoading] = useState(true);
  const [adopting, setAdopting] = useState(false);
  const [message, setMessage] = useState("");

  const chapterNo = parseInt(ch, 10);

  useEffect(() => {
    api.getVersions(id, chapterNo).then(async (res) => {
      if (res.ok) {
        const data: Version[] = await res.json();
        setVersions(data);
        const adopted = data.find((v) => v.is_adopted);
        setSelectedVersion(adopted?.version ?? data[data.length - 1]?.version ?? null);
      } else if (res.status === 401) {
        router.push("/login");
      }
      setLoading(false);
    });
  }, [id, chapterNo, router]);

  async function handleAdopt(version: number) {
    setAdopting(true);
    setMessage("");
    try {
      const res = await api.adoptVersion(id, chapterNo, version);
      if (res.ok) {
        setVersions((prev) => prev.map((v) => ({ ...v, is_adopted: v.version === version })));
        setMessage(`Version ${version} adopted successfully.`);
      } else {
        setMessage("Failed to adopt version.");
      }
    } finally {
      setAdopting(false);
    }
  }

  const currentVersion = versions.find((v) => v.version === selectedVersion);
  const otherVersions = versions.filter((v) => v.version !== selectedVersion);
  const adoptedVersion = versions.find((v) => v.is_adopted);

  if (loading) {
    return (
      <AppShell
        crumbs={[
          { label: "Dashboard", href: "/dashboard" },
          { label: "Task", href: `/tasks/${id}` },
          { label: "Chapters", href: `/tasks/${id}/chapters` },
          { label: `Ch ${chapterNo}` },
        ]}
      >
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
        { label: "Chapters", href: `/tasks/${id}/chapters` },
        { label: `第 ${chapterNo} 章` },
      ]}
    >
      <div style={{ padding: 22, display: "flex", flexDirection: "column", gap: 16 }}>
        {/* Header */}
        <div style={{ display: "flex", alignItems: "flex-start", gap: 14 }}>
          <Link href={`/tasks/${id}/chapters`} className="btn ghost">
            <span className="mono">←</span> 返回章节列表
          </Link>
          <div>
            <div
              className="mono"
              style={{ fontSize: 10.5, letterSpacing: "0.12em", color: "var(--fg-mute)", textTransform: "uppercase" }}
            >
              Task · {id.slice(0, 16)} / Chapter Review
            </div>
            <h1 style={{ margin: "4px 0 0", fontSize: 22, fontWeight: 600 }}>
              第 {chapterNo} 章
            </h1>
            <div className="mono" style={{ fontSize: 11, color: "var(--fg-dim)", marginTop: 4 }}>
              {versions.length} 个版本 · is_active 版本锁定
            </div>
          </div>
          <div style={{ flex: 1 }} />
          {message && (
            <span
              className="pill success"
              style={{ fontSize: 11, padding: "4px 10px" }}
            >
              {message}
            </span>
          )}
        </div>

        {/* 2-col layout */}
        <div style={{ display: "flex", gap: 16, alignItems: "flex-start" }}>
          {/* Left: version list */}
          <div style={{ width: 220, flexShrink: 0, display: "flex", flexDirection: "column", gap: 10 }}>
            <div className="card" style={{ overflow: "hidden" }}>
              <div className="card-h"><span className="t">Versions · {versions.length}</span></div>
              <div>
                {versions.map((v) => (
                  <div
                    key={v.version}
                    onClick={() => setSelectedVersion(v.version)}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 10,
                      padding: "10px 14px",
                      borderBottom: "1px solid var(--line-soft)",
                      cursor: "pointer",
                      background: selectedVersion === v.version ? "var(--bg-elev2)" : "transparent",
                    }}
                  >
                    <div style={{ flex: 1 }}>
                      <div
                        className="mono"
                        style={{
                          fontSize: 12,
                          color: selectedVersion === v.version ? "var(--fg)" : "var(--fg-soft)",
                          fontWeight: selectedVersion === v.version ? 600 : 400,
                        }}
                      >
                        v{v.version}
                        {v.is_adopted && (
                          <span
                            className="pill success"
                            style={{ marginLeft: 6, fontSize: 9.5, padding: "0px 4px" }}
                          >
                            is_active
                          </span>
                        )}
                      </div>
                      <div className="mono" style={{ fontSize: 10, color: "var(--fg-dim)", marginTop: 2 }}>
                        {v.word_count != null ? `${v.word_count}字` : ""}
                        {v.flags.length > 0 ? " · " + v.flags.length + " flags" : ""}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Adopt button */}
            {currentVersion && !currentVersion.is_adopted && (
              <button
                className="btn primary"
                onClick={() => handleAdopt(currentVersion.version)}
                disabled={adopting}
                style={{ width: "100%", justifyContent: "center" }}
              >
                {adopting ? "采用中…" : `采用 v${currentVersion.version}`}
              </button>
            )}

            {/* Compare toggle */}
            {versions.length > 1 && (
              <button
                className="btn"
                onClick={() => setViewMode(viewMode === "diff" ? "single" : "diff")}
                style={{ width: "100%", justifyContent: "center" }}
              >
                {viewMode === "diff" ? "单版本视图" : "并排对比"}
              </button>
            )}
          </div>

          {/* Right: content */}
          <div style={{ flex: 1, minWidth: 0 }}>
            {viewMode === "diff" && versions.length > 1 ? (
              /* Side-by-side diff */
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                {[adoptedVersion || versions[0], versions[versions.length - 1]]
                  .filter(Boolean)
                  .map((v, idx) => (
                    <div key={v!.version}>
                      <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6 }}>
                        <span className={`pill ${v!.is_adopted ? "success" : "warn"}`} style={{ fontSize: 10 }}>
                          v{v!.version} {v!.is_adopted ? "· is_active" : "· 待采用"}
                        </span>
                        <span className="mono" style={{ fontSize: 10.5, color: "var(--fg-mute)" }}>
                          {v!.word_count ?? 0}字 ·{" "}
                          {new Date(v!.created_at).toLocaleTimeString("zh-CN", { hour12: false })}
                        </span>
                      </div>
                      <div
                        style={{
                          fontSize: 12.5,
                          lineHeight: 1.7,
                          color: "var(--fg-soft)",
                          background: idx === 1
                            ? "color-mix(in oklch, var(--accent) 4%, var(--bg))"
                            : "var(--bg)",
                          border: idx === 1
                            ? "1px solid color-mix(in oklch, var(--accent) 30%, transparent)"
                            : "1px solid var(--line-soft)",
                          borderRadius: 4,
                          padding: 12,
                          maxHeight: 500,
                          overflow: "auto",
                          whiteSpace: "pre-wrap",
                          fontFamily: "var(--font-mono)",
                        }}
                      >
                        {v!.content || "（内容为空）"}
                      </div>
                      {!v!.is_adopted && (
                        <div style={{ marginTop: 8 }}>
                          <button
                            className="btn sm primary"
                            onClick={() => handleAdopt(v!.version)}
                            disabled={adopting}
                          >
                            {adopting ? "采用中…" : `采用 v${v!.version} 为 is_active`}
                          </button>
                        </div>
                      )}
                    </div>
                  ))}
              </div>
            ) : currentVersion ? (
              /* Single version */
              <div className="card">
                <div className="card-h">
                  <span className="t">
                    第 {chapterNo} 章 · v{currentVersion.version}
                    {currentVersion.is_adopted && (
                      <span className="pill success" style={{ marginLeft: 8, fontSize: 10 }}>
                        is_active
                      </span>
                    )}
                  </span>
                  <div className="spacer" />
                  <span className="mono" style={{ fontSize: 10.5, color: "var(--fg-mute)" }}>
                    {currentVersion.word_count ?? 0}字 ·{" "}
                    {new Date(currentVersion.created_at).toLocaleString("zh-CN", { hour12: false })}
                  </span>
                </div>

                {/* Flags */}
                {currentVersion.flags.length > 0 && (
                  <div
                    style={{
                      padding: "10px 14px",
                      borderBottom: "1px solid var(--line)",
                      display: "flex",
                      flexWrap: "wrap",
                      gap: 6,
                    }}
                  >
                    {currentVersion.flags.map((flag) => (
                      <span
                        key={flag}
                        title={currentVersion.flag_reasons[flag]}
                        className="pill warn"
                        style={{ fontSize: 10 }}
                      >
                        {flag}
                      </span>
                    ))}
                  </div>
                )}

                {/* Flag reasons */}
                {Object.keys(currentVersion.flag_reasons).length > 0 && (
                  <div
                    style={{
                      padding: "10px 14px",
                      borderBottom: "1px solid var(--line)",
                      background: "color-mix(in oklch, var(--warn) 5%, var(--bg))",
                    }}
                  >
                    {Object.entries(currentVersion.flag_reasons).map(([flag, reason]) => (
                      <div
                        key={flag}
                        className="mono"
                        style={{ fontSize: 10.5, color: "var(--warn)", marginBottom: 2 }}
                      >
                        <span style={{ color: "var(--fg-mute)" }}>{flag}: </span>
                        {reason}
                      </div>
                    ))}
                  </div>
                )}

                {/* Content */}
                <div
                  className="card-b"
                  style={{
                    fontSize: 13,
                    lineHeight: 1.75,
                    color: "var(--fg)",
                    maxHeight: 500,
                    overflow: "auto",
                    whiteSpace: "pre-wrap",
                  }}
                >
                  {currentVersion.content || "（内容为空）"}
                </div>

                <div className="divider" />
                <div
                  className="card-b"
                  style={{ display: "flex", gap: 10, alignItems: "center" }}
                >
                  <span className="mono" style={{ fontSize: 11, color: "var(--fg-mute)" }}>
                    字数 {currentVersion.word_count ?? 0}
                    {currentVersion.flags.length > 0
                      ? " · " + currentVersion.flags.join(" · ")
                      : " · 无标记"}
                  </span>
                  <div style={{ flex: 1 }} />
                  {otherVersions.length > 0 && (
                    <div className="seg" style={{ fontSize: 11 }}>
                      <button
                        className={selectedVersion === currentVersion.version ? "on" : ""}
                        onClick={() => setSelectedVersion(currentVersion.version)}
                      >
                        v{currentVersion.version}
                        {currentVersion.is_adopted ? " · is_active" : ""}
                      </button>
                      {otherVersions.map((v) => (
                        <button
                          key={v.version}
                          className={selectedVersion === v.version ? "on" : ""}
                          onClick={() => setSelectedVersion(v.version)}
                        >
                          v{v.version}
                          {v.is_adopted ? " · is_active" : ""}
                        </button>
                      ))}
                    </div>
                  )}
                  {!currentVersion.is_adopted && (
                    <button
                      className="btn sm primary"
                      onClick={() => handleAdopt(currentVersion.version)}
                      disabled={adopting}
                    >
                      {adopting ? "采用中…" : `采用 v${currentVersion.version} 为 is_active`}
                    </button>
                  )}
                </div>
              </div>
            ) : (
              <div
                className="card"
                style={{ padding: 40, textAlign: "center", color: "var(--fg-mute)", fontSize: 12 }}
              >
                No versions available.
              </div>
            )}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
