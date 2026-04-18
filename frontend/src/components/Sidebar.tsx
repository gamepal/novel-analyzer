"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";

interface Props {
  taskCount?: number;
  runningCount?: number;
  doneCount?: number;
}

export default function Sidebar({ taskCount = 0, runningCount = 0, doneCount = 0 }: Props) {
  const pathname = usePathname();

  const items = [
    { href: "/dashboard", icn: "■", label: "任务总览", count: taskCount },
    { href: "/tasks/new", icn: "↑", label: "上传任务" },
    { href: "/tasks", icn: "◧", label: "章节审核", count: doneCount + runningCount },
  ];

  const admin = [
    { href: "/admin/model-plans", icn: "M", label: "模型方案" },
    { href: "/admin/users", icn: "U", label: "用户管理" },
  ];

  function isActive(href: string) {
    if (href === "/dashboard") return pathname === "/dashboard" || pathname === "/";
    return pathname.startsWith(href);
  }

  return (
    <nav className="sidebar">
      <div className="side-group">
        <div className="ttl">工作区</div>
        {items.map((it) => (
          <Link
            key={it.href}
            href={it.href}
            className={`side-item ${isActive(it.href) ? "active" : ""}`}
          >
            <span className="icn">{it.icn}</span>
            <span>{it.label}</span>
            {it.count != null && <span className="count">{it.count}</span>}
          </Link>
        ))}
      </div>

      <div className="side-group">
        <div className="ttl">管理员</div>
        {admin.map((it) => (
          <Link
            key={it.href}
            href={it.href}
            className={`side-item ${isActive(it.href) ? "active" : ""}`}
          >
            <span className="icn">{it.icn}</span>
            <span>{it.label}</span>
          </Link>
        ))}
      </div>

      <div style={{ flex: 1 }} />

      <div className="side-stats">
        <div className="row"><span>处理中</span><b>{runningCount}</b></div>
        <div className="row"><span>完成</span><b>{doneCount}</b></div>
        <div className="row"><span>总任务</span><b>{taskCount}</b></div>
      </div>
    </nav>
  );
}
