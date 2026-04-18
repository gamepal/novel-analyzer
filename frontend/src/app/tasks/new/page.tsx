"use client";
import { useState, useRef, DragEvent, ChangeEvent, useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import AppShell from "@/components/AppShell";

interface ModelPlan {
  id: string;
  plan_name: string;
  stage_b_primary?: string;
  stage_cd_primary?: string;
  stage_e_primary?: string;
}

export default function NewTaskPage() {
  const router = useRouter();
  const [file, setFile] = useState<File | null>(null);
  const [modelPlans, setModelPlans] = useState<ModelPlan[]>([]);
  const [selectedPlan, setSelectedPlan] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api.getModelPlans().then(async (res) => {
      if (res.ok) {
        const data = await res.json();
        const plans: ModelPlan[] = Array.isArray(data) ? data : data.items ?? [];
        setModelPlans(plans);
        if (plans.length > 0) setSelectedPlan(plans[0].id);
      }
    });
  }, []);

  function validateFile(f: File): string {
    if (!f.name.endsWith(".txt")) return "Only .txt files are accepted.";
    if (f.size > 5 * 1024 * 1024) return "File must be smaller than 5 MB.";
    return "";
  }

  function handleFileChange(f: File) {
    const err = validateFile(f);
    if (err) { setError(err); setFile(null); return; }
    setError("");
    setFile(f);
  }

  function onInputChange(e: ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0];
    if (f) handleFileChange(f);
  }

  function onDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setDragging(false);
    const f = e.dataTransfer.files?.[0];
    if (f) handleFileChange(f);
  }

  async function handleSubmit() {
    if (!file) { setError("Please select a file."); return; }
    if (!selectedPlan) { setError("Please select a model plan."); return; }
    setLoading(true);
    setError("");
    try {
      const res = await api.createTask(file, selectedPlan);
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        setError(data.detail || "Failed to create task.");
        return;
      }
      const data = await res.json();
      router.push(`/tasks/${data.id}`);
    } catch {
      setError("Network error. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <AppShell crumbs={[{ label: "Dashboard", href: "/dashboard" }, { label: "上传任务" }]}>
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
            Workspace / Upload
          </div>
          <h1 style={{ margin: "4px 0 0", fontSize: 22, fontWeight: 600 }}>上传任务</h1>
          <div style={{ fontSize: 12, color: "var(--fg-mute)", marginTop: 4 }}>
            TXT 单文件 ≤ 5MB · 5,000–1,000,000 字 · UTF-8 自动转码 · 模型方案启动后冻结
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
            style={{ display: "none" }}
            onChange={onInputChange}
          />
          <div className="mono" style={{ fontSize: 28, color: "var(--fg-mute)" }}>↥</div>
          {file ? (
            <div style={{ marginTop: 8 }}>
              <div style={{ fontSize: 14, color: "var(--ok)", fontWeight: 500 }}>{file.name}</div>
              <div className="mono" style={{ fontSize: 11, color: "var(--fg-mute)", marginTop: 4 }}>
                {(file.size / 1024).toFixed(1)} KB · 就绪
              </div>
            </div>
          ) : (
            <>
              <div style={{ fontSize: 14, marginTop: 8 }}>
                拖拽 TXT 到此处，或{" "}
                <span style={{ color: "var(--accent)", cursor: "pointer" }}>点击选择</span>
              </div>
              <div className="mono" style={{ fontSize: 11, color: "var(--fg-dim)", marginTop: 6 }}>
                多文件支持 · 相同 SHA-256 视为重复
              </div>
            </>
          )}
        </div>

        {/* File pre-check */}
        {file && (
          <div className="card">
            <div className="card-h">
              <span className="t">预检队列 · 1</span>
              <div className="spacer" />
              <span className="mono" style={{ fontSize: 11, color: "var(--fg-mute)" }}>通过 1</span>
            </div>
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "1fr 100px 110px",
                gap: 12,
                padding: "12px 14px",
                alignItems: "center",
              }}
            >
              <div>
                <div style={{ fontSize: 13 }}>{file.name}</div>
                <div className="mono" style={{ fontSize: 10.5, color: "var(--fg-dim)", marginTop: 2 }}>
                  {(file.size / 1024).toFixed(1)} KB
                </div>
              </div>
              <span className="pill neutral" style={{ textTransform: "uppercase" }}>TXT</span>
              <span className="pill success"><span className="dot" />通过</span>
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
              <div className="mono" style={{ fontSize: 11, color: "var(--fg-mute)" }}>
                Loading model plans…
              </div>
            ) : (
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(240px, 1fr))", gap: 10 }}>
                {modelPlans.map((p) => {
                  const selected = selectedPlan === p.id;
                  return (
                    <div
                      key={p.id}
                      onClick={() => setSelectedPlan(p.id)}
                      style={{
                        padding: 12,
                        border: `1px solid ${selected ? "color-mix(in oklch, var(--accent) 50%, transparent)" : "var(--line)"}`,
                        borderRadius: 5,
                        background: selected
                          ? "color-mix(in oklch, var(--accent) 5%, var(--bg))"
                          : "var(--bg)",
                        cursor: "pointer",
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
                        <strong style={{ fontSize: 13 }}>{p.plan_name}</strong>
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
            style={{ padding: "8px 12px", fontSize: 12, alignSelf: "flex-start" }}
          >
            {error}
          </div>
        )}

        <div style={{ display: "flex", justifyContent: "flex-end", gap: 10 }}>
          <Link href="/dashboard" className="btn">取消</Link>
          <button
            className="btn primary"
            onClick={handleSubmit}
            disabled={loading || !file}
          >
            {loading ? "上传中…" : "启动任务"}
          </button>
        </div>
      </div>
    </AppShell>
  );
}
