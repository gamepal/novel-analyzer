"use client";

export interface StatusMeta {
  label: string;
  tone: "active" | "success" | "warn" | "danger" | "neutral";
}

export const STATUS_META: Record<string, StatusMeta> = {
  UPLOADED:        { label: "排队中",    tone: "neutral" },
  PROCESSING_B:    { label: "B 阶段",   tone: "active" },
  PROCESSING_C:    { label: "C 阶段",   tone: "active" },
  PROCESSING_D:    { label: "D 阶段",   tone: "active" },
  PROCESSING_E:    { label: "E 阶段",   tone: "active" },
  PROCESSING_F:    { label: "F 阶段",   tone: "active" },
  DONE:            { label: "已完成",   tone: "success" },
  DONE_DEGRADED:   { label: "降级完成", tone: "warn" },
  FAILED:          { label: "失败",     tone: "danger" },
  OVERLIMIT:       { label: "超限",     tone: "danger" },
  QUALITY_ERROR:   { label: "质量异常", tone: "danger" },
};

function getStatusMeta(status: string): StatusMeta {
  if (STATUS_META[status]) return STATUS_META[status];
  if (status.startsWith("PROCESSING_")) return { label: status, tone: "active" };
  return { label: status, tone: "neutral" };
}

interface Props {
  status: string;
  small?: boolean;
}

export default function StatusPill({ status, small }: Props) {
  const meta = getStatusMeta(status);
  const cls = meta.tone === "active"
    ? "pill active"
    : meta.tone === "success"
    ? "pill success"
    : meta.tone === "warn"
    ? "pill warn"
    : meta.tone === "danger"
    ? "pill danger"
    : "pill neutral";

  return (
    <span className={cls} style={small ? { fontSize: "10px", padding: "1px 6px" } : {}}>
      <span className="dot" />
      {meta.label}
    </span>
  );
}
