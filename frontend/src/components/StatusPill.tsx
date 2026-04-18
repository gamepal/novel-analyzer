"use client";

export interface StatusMeta {
  label: string;
  tone: "active" | "success" | "warn" | "danger" | "neutral";
}

export const STATUS_META: Record<string, StatusMeta> = {
  UPLOADED:        { label: "QUEUED",       tone: "neutral" },
  PROCESSING_B:    { label: "STAGE B",      tone: "active" },
  PROCESSING_C:    { label: "STAGE C",      tone: "active" },
  PROCESSING_D:    { label: "STAGE D",      tone: "active" },
  PROCESSING_E:    { label: "STAGE E",      tone: "active" },
  PROCESSING_F:    { label: "STAGE F",      tone: "active" },
  DONE:            { label: "DONE",         tone: "success" },
  DONE_DEGRADED:   { label: "DONE ↓",       tone: "warn" },
  FAILED:          { label: "FAILED",       tone: "danger" },
  OVERLIMIT:       { label: "OVERLIMIT",    tone: "danger" },
  QUALITY_ERROR:   { label: "QUALITY ERR",  tone: "danger" },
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
