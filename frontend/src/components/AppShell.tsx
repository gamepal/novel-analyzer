"use client";
import Topbar from "./Topbar";
import Sidebar from "./Sidebar";

interface Crumb {
  label: string;
  href?: string;
}

interface Props {
  children: React.ReactNode;
  crumbs?: Crumb[];
  taskCount?: number;
  runningCount?: number;
  doneCount?: number;
}

export default function AppShell({
  children,
  crumbs,
  taskCount,
  runningCount,
  doneCount,
}: Props) {
  return (
    <div className="app">
      <Topbar crumbs={crumbs} />
      <Sidebar
        taskCount={taskCount}
        runningCount={runningCount}
        doneCount={doneCount}
      />
      <main className="main">{children}</main>
    </div>
  );
}
