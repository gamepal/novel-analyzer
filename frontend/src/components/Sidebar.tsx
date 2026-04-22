"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { api } from "@/lib/api";

interface Props {
  taskCount?: number;
  runningCount?: number;
  doneCount?: number;
}

interface StatusCounts {
  total: number;
  running: number;
  done: number;
  failed: number;
}

export default function Sidebar({ taskCount, runningCount, doneCount }: Props) {
  const pathname = usePathname();
  const [fetched, setFetched] = useState<StatusCounts | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const res = await api.getStatusCounts();
        if (!res.ok || cancelled) return;
        const data: StatusCounts = await res.json();
        if (!cancelled) setFetched(data);
      } catch {
        /* session modal handles auth errors */
      }
    }
    load();
    const interval = setInterval(load, 10_000);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, []);

  // 真实全量来自 /stats/status-counts；dashboard 传入的 props 仅作为即时覆盖（保留原行为）
  const effectiveTotal = taskCount ?? fetched?.total ?? 0;
  const effectiveRunning = runningCount ?? fetched?.running ?? 0;
  const effectiveDone = doneCount ?? fetched?.done ?? 0;

  const items = [
    { href: "/dashboard", icn: "■", label: "任务总览", count: effectiveTotal },
    { href: "/tasks/new", icn: "↑", label: "上传任务" },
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
        <div className="row"><span>处理中</span><b>{effectiveRunning}</b></div>
        <div className="row"><span>完成</span><b>{effectiveDone}</b></div>
        <div className="row"><span>总任务</span><b>{effectiveTotal}</b></div>
      </div>
    </nav>
  );
}
