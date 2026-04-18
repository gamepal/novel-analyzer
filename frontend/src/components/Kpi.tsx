"use client";

interface Props {
  label: string;
  value: string | number;
  sub?: string;
  tone?: "neutral" | "active" | "success" | "danger" | "warn";
}

export default function Kpi({ label, value, sub, tone = "neutral" }: Props) {
  const color =
    tone === "active"
      ? "var(--accent)"
      : tone === "success"
      ? "var(--ok)"
      : tone === "danger"
      ? "var(--danger)"
      : tone === "warn"
      ? "var(--warn)"
      : "var(--fg)";

  return (
    <div className="card" style={{ padding: 14 }}>
      <div
        className="mono"
        style={{
          fontSize: 10,
          letterSpacing: "0.1em",
          color: "var(--fg-mute)",
          textTransform: "uppercase",
        }}
      >
        {label}
      </div>
      <div
        style={{
          display: "flex",
          alignItems: "baseline",
          gap: 6,
          marginTop: 4,
        }}
      >
        <span
          className="mono tnum"
          style={{
            fontSize: 28,
            fontWeight: 500,
            color,
            letterSpacing: "-0.02em",
          }}
        >
          {value}
        </span>
      </div>
      {sub && (
        <div style={{ fontSize: 11, color: "var(--fg-mute)", marginTop: 2 }}>
          {sub}
        </div>
      )}
    </div>
  );
}
