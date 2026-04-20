"use client";

type Props = {
  open: boolean;
  onConfirm: () => void;
};

export default function SessionRevokedModal({ open, onConfirm }: Props) {
  if (!open) return null;
  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(0,0,0,0.6)",
        display: "grid",
        placeItems: "center",
        zIndex: 9999,
      }}
      role="dialog"
      aria-modal="true"
    >
      <div
        className="card"
        style={{
          width: "min(420px, 90vw)",
          padding: 24,
          background: "var(--bg)",
          border: "1px solid var(--border, #333)",
          borderRadius: 10,
        }}
      >
        <div style={{ fontSize: 16, fontWeight: 600, marginBottom: 12 }}>
          您已在另一台设备登录
        </div>
        <div style={{ fontSize: 13, color: "var(--fg-mute)", marginBottom: 20, lineHeight: 1.6 }}>
          为保障账号安全，此设备已下线。请重新登录以继续使用。
        </div>
        <button
          className="btn primary"
          onClick={onConfirm}
          style={{ width: "100%", padding: "10px 12px", fontSize: 13 }}
        >
          重新登录
        </button>
      </div>
    </div>
  );
}
