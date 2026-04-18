// Shared layout: topbar + sidebar
const { useState, useEffect, useMemo, useRef } = React;

function fmtNum(n) {
  if (n == null) return '—';
  if (n >= 1_000_000) return (n / 1_000_000).toFixed(2) + 'M';
  if (n >= 1_000) return (n / 1_000).toFixed(1) + 'k';
  return String(n);
}
function fmtWords(n) {
  if (n == null) return '—';
  if (n >= 10000) return (n / 10000).toFixed(1) + '万';
  return String(n);
}
function pct(x) { return Math.round(x * 100) + '%'; }

function StatusPill({ status, small }) {
  const meta = window.STATUS_META[status];
  if (!meta) return null;
  const cls = meta.tone === 'active' ? 'active' : meta.tone === 'success' ? 'success' : meta.tone === 'warn' ? 'warn' : meta.tone === 'danger' ? 'danger' : 'neutral';
  return (
    <span className={`pill ${cls}`} style={small ? { fontSize: '10px', padding: '1px 6px' } : {}}>
      <span className="dot" />
      {meta.label}
    </span>
  );
}

function Topbar({ route, onNav, crumbs }) {
  return (
    <div className="topbar">
      <div className="brand">
        <div className="brand-mark">N</div>
        <span>Novel Outline Engine</span>
        <span className="tag">INTERNAL · v3.0</span>
      </div>
      <div className="crumbs">
        {(crumbs || []).map((c, i) => (
          <React.Fragment key={i}>
            {i > 0 && <span className="sep mono">›</span>}
            <span className={i === crumbs.length - 1 ? 'current' : ''}>{c}</span>
          </React.Fragment>
        ))}
      </div>
      <div className="spacer" />
      <div className="health"><span className="dot" /> Redis · Worker×3 · WS</div>
      <div className="u">
        <span>ops.wang</span>
        <div className="avatar">OW</div>
      </div>
    </div>
  );
}

function Sidebar({ route, onNav }) {
  const tasks = window.MOCK_TASKS;
  const counts = useMemo(() => {
    const c = { all: tasks.length, running: 0, done: 0, fail: 0, queue: 0 };
    tasks.forEach(t => {
      if (t.status.startsWith('PROCESSING')) c.running++;
      else if (t.status === 'DONE' || t.status === 'DONE_DEGRADED') c.done++;
      else if (t.status === 'FAILED' || t.status === 'OVERLIMIT' || t.status === 'QUALITY_ERROR') c.fail++;
      else if (t.status === 'UPLOADED') c.queue++;
    });
    return c;
  }, [tasks]);

  const items = [
    { id: 'dashboard', icn: '■', label: '任务总览', count: counts.all },
    { id: 'upload', icn: '↑', label: '上传任务' },
    { id: 'review', icn: '◧', label: '章节审核', count: counts.done + counts.running },
    { id: 'completion', icn: '✓', label: '完成报告', count: counts.done },
  ];
  const admin = [
    { id: 'plans', icn: 'M', label: '模型方案' },
    { id: 'users', icn: 'U', label: '用户管理' },
    { id: 'audit', icn: 'A', label: '审计日志' },
  ];

  return (
    <nav className="sidebar">
      <div className="side-group">
        <div className="ttl">工作区</div>
        {items.map(it => (
          <div key={it.id} className={`side-item ${route === it.id ? 'active' : ''}`} onClick={() => onNav(it.id)}>
            <span className="icn">{it.icn}</span>
            <span>{it.label}</span>
            {it.count != null && <span className="count">{it.count}</span>}
          </div>
        ))}
      </div>
      <div className="side-group">
        <div className="ttl">管理员</div>
        {admin.map(it => (
          <div key={it.id} className={`side-item ${route === it.id ? 'active' : ''}`} onClick={() => onNav(it.id)}>
            <span className="icn">{it.icn}</span>
            <span>{it.label}</span>
          </div>
        ))}
      </div>
      <div style={{ flex: 1 }} />
      <div className="side-stats">
        <div className="row"><span>今日入库</span><b>47</b></div>
        <div className="row"><span>处理中</span><b>{counts.running}</b></div>
        <div className="row"><span>合格率</span><b>83.2%</b></div>
        <div className="row"><span>Token 日耗</span><b>38.2M</b></div>
        <div className="row" style={{ marginTop: 6, paddingTop: 6, borderTop: '1px solid var(--line)' }}>
          <span>Anthropic 余额</span><b style={{ color: 'var(--ok)' }}>$1,240</b>
        </div>
        <div className="row"><span>Moonshot 余额</span><b style={{ color: 'var(--warn)' }}>¥318</b></div>
        <div className="row"><span>Google 余额</span><b>$902</b></div>
      </div>
    </nav>
  );
}

Object.assign(window, { StatusPill, Topbar, Sidebar, fmtNum, fmtWords, pct });
