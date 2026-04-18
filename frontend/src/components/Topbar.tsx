"use client";

interface Crumb {
  label: string;
  href?: string;
}

interface Props {
  crumbs?: Crumb[];
}

export default function Topbar({ crumbs }: Props) {
  return (
    <div className="topbar">
      <div className="brand">
        <div className="brand-mark">N</div>
        <span>Novel Outline Engine</span>
        <span className="tag">INTERNAL · v3.0</span>
      </div>

      {crumbs && crumbs.length > 0 && (
        <div className="crumbs">
          {crumbs.map((c, i) => (
            <span key={i} style={{ display: "flex", alignItems: "center", gap: 8 }}>
              {i > 0 && <span className="sep mono">›</span>}
              <span className={i === crumbs.length - 1 ? "current" : ""}>{c.label}</span>
            </span>
          ))}
        </div>
      )}

      <div className="spacer" />

      <div className="health">
        <span className="dot" />
        Redis · Worker×3 · WS
      </div>

      <div className="u">
        <span>ops</span>
        <div className="avatar">OP</div>
      </div>
    </div>
  );
}
