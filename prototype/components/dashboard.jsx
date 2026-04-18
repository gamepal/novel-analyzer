// Dashboard view: task list with filters, status matrix, batch actions
function Dashboard({ onOpenTask }) {
  const [filter, setFilter] = useState('all');
  const [selected, setSelected] = useState(new Set());
  const [sortBy, setSortBy] = useState('started');
  const tasks = window.MOCK_TASKS;

  const filtered = useMemo(() => {
    let arr = tasks;
    if (filter === 'running') arr = tasks.filter(t => t.status.startsWith('PROCESSING') || t.status === 'UPLOADED');
    else if (filter === 'done') arr = tasks.filter(t => t.status === 'DONE' || t.status === 'DONE_DEGRADED');
    else if (filter === 'fail') arr = tasks.filter(t => ['FAILED','OVERLIMIT','QUALITY_ERROR'].includes(t.status));
    return arr;
  }, [filter, tasks]);

  const kpis = useMemo(() => ({
    total: tasks.length,
    running: tasks.filter(t => t.status.startsWith('PROCESSING')).length,
    done: tasks.filter(t => t.status === 'DONE' || t.status === 'DONE_DEGRADED').length,
    fail: tasks.filter(t => ['FAILED','OVERLIMIT','QUALITY_ERROR'].includes(t.status)).length,
  }), [tasks]);

  const hourBins = [6,7,8,9,10,11,12,13,14,15,16,17,18,19,20];
  const throughput = [2,3,4,5,6,4,7,9,8,6,7,5,8,7,4];

  return (
    <div style={{ padding: 22, display: 'flex', flexDirection: 'column', gap: 18 }}>
      {/* Header */}
      <div style={{ display: 'flex', alignItems: 'flex-end', gap: 16 }}>
        <div>
          <div className="mono" style={{ fontSize: 10.5, letterSpacing: '0.12em', color: 'var(--fg-mute)', textTransform: 'uppercase' }}>Workspace / Dashboard</div>
          <h1 style={{ margin: '4px 0 0', fontSize: 22, fontWeight: 600, letterSpacing: '-0.01em' }}>任务总览</h1>
          <div style={{ color: 'var(--fg-mute)', fontSize: 12, marginTop: 2 }}>5,000 本标准化纲要生成 · 日均 20–80 本</div>
        </div>
        <div style={{ flex: 1 }} />
        <button className="btn">导出 CSV</button>
        <button className="btn primary">+ 上传小说</button>
      </div>

      {/* KPIs + throughput */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr 1fr 1.4fr', gap: 12 }}>
        <Kpi label="总任务" value={kpis.total} sub="今日累计" tone="neutral" />
        <Kpi label="处理中" value={kpis.running} sub={`Worker 3/4 饱和`} tone="active" />
        <Kpi label="完成" value={kpis.done} sub="含降级 1 本" tone="success" />
        <Kpi label="异常" value={kpis.fail} sub="可重启 3 本" tone="danger" />
        <div className="card" style={{ padding: 12 }}>
          <div className="mono" style={{ fontSize: 10, letterSpacing: '0.1em', color: 'var(--fg-mute)', textTransform: 'uppercase' }}>Throughput · 今日 / 小时</div>
          <div style={{ display: 'flex', alignItems: 'flex-end', gap: 2, height: 42, marginTop: 8 }}>
            {throughput.map((v, i) => (
              <div key={i} style={{
                flex: 1,
                height: `${(v / 10) * 100}%`,
                background: i === 8 ? 'var(--accent)' : 'var(--line)',
                borderRadius: 1,
              }} />
            ))}
          </div>
          <div className="mono" style={{ fontSize: 9.5, color: 'var(--fg-dim)', display: 'flex', justifyContent: 'space-between', marginTop: 3 }}>
            <span>06:00</span><span>14:00</span><span>20:00</span>
          </div>
        </div>
      </div>

      {/* Filter tabs */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
        <div style={{ display: 'flex', gap: 2, background: 'var(--bg-elev)', border: '1px solid var(--line)', borderRadius: 4, padding: 2 }}>
          {[
            ['all', '全部', kpis.total],
            ['running', '处理中', kpis.running + tasks.filter(t => t.status === 'UPLOADED').length],
            ['done', '完成', kpis.done],
            ['fail', '异常', kpis.fail],
          ].map(([k, label, n]) => (
            <button
              key={k}
              className="btn ghost sm"
              onClick={() => setFilter(k)}
              style={{
                background: filter === k ? 'var(--bg-hover)' : 'transparent',
                color: filter === k ? 'var(--fg)' : 'var(--fg-mute)',
                border: 'none',
              }}
            >
              {label} <span className="mono" style={{ color: 'var(--fg-dim)', marginLeft: 4 }}>{n}</span>
            </button>
          ))}
        </div>
        <div style={{ flex: 1 }} />
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 12, color: 'var(--fg-mute)' }}>
          <input
            placeholder="搜索 file_hash / 文件名 / task_id"
            style={{
              background: 'var(--bg-elev)',
              border: '1px solid var(--line)',
              borderRadius: 4,
              padding: '5px 10px',
              width: 280,
              fontFamily: 'var(--font-mono)',
              fontSize: 11.5,
              color: 'var(--fg)',
              outline: 'none',
            }}
          />
          <span className="mono" style={{ fontSize: 10, padding: '2px 5px', border: '1px solid var(--line)', borderRadius: 3, color: 'var(--fg-dim)' }}>⌘K</span>
        </div>
      </div>

      {/* Task table */}
      <div className="card" style={{ overflow: 'hidden' }}>
        <table className="tbl">
          <thead>
            <tr>
              <th style={{ width: 32 }}><input type="checkbox" style={{ accentColor: 'var(--accent)' }} /></th>
              <th>TASK / FILE</th>
              <th style={{ width: 140 }}>STATUS</th>
              <th style={{ width: 200 }}>PROGRESS</th>
              <th style={{ width: 110 }}>WORDS</th>
              <th style={{ width: 110 }}>TIER</th>
              <th style={{ width: 140 }}>TOKENS</th>
              <th style={{ width: 80 }}>FLAG</th>
              <th style={{ width: 60 }}></th>
            </tr>
          </thead>
          <tbody>
            {filtered.map(t => <TaskRow key={t.id} t={t} onOpen={onOpenTask} />)}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function Kpi({ label, value, sub, tone }) {
  const color = tone === 'active' ? 'var(--accent)' : tone === 'success' ? 'var(--ok)' : tone === 'danger' ? 'var(--danger)' : 'var(--fg)';
  return (
    <div className="card" style={{ padding: 14 }}>
      <div className="mono" style={{ fontSize: 10, letterSpacing: '0.1em', color: 'var(--fg-mute)', textTransform: 'uppercase' }}>{label}</div>
      <div style={{ display: 'flex', alignItems: 'baseline', gap: 6, marginTop: 4 }}>
        <span className="mono tnum" style={{ fontSize: 28, fontWeight: 500, color, letterSpacing: '-0.02em' }}>{value}</span>
      </div>
      <div style={{ fontSize: 11, color: 'var(--fg-mute)', marginTop: 2 }}>{sub}</div>
    </div>
  );
}

function TaskRow({ t, onOpen }) {
  const meta = window.STATUS_META[t.status];
  const barTone = meta.tone === 'danger' ? 'danger' : meta.tone === 'success' ? 'ok' : meta.tone === 'warn' ? 'warn' : '';
  const tokenPct = t.tokens_used / t.tokens_cap;
  return (
    <tr onClick={() => onOpen(t.id)}>
      <td onClick={e => e.stopPropagation()}><input type="checkbox" style={{ accentColor: 'var(--accent)' }} /></td>
      <td>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <div>
            <div style={{ color: 'var(--fg)', fontWeight: 500 }}>{t.file_name}</div>
            <div className="mono" style={{ fontSize: 10.5, color: 'var(--fg-dim)', marginTop: 2 }}>
              {t.id} · sha:{t.file_hash.slice(0, 8)} · run {t.run_no}
            </div>
          </div>
        </div>
      </td>
      <td><StatusPill status={t.status} /></td>
      <td>
        <div className={`bar ${barTone}`} style={{ width: 140 }}><span style={{ width: `${t.progress * 100}%` }} /></div>
        <div className="mono" style={{ fontSize: 10.5, color: 'var(--fg-mute)', marginTop: 4 }}>{t.stage_detail}</div>
      </td>
      <td className="num">{fmtWords(t.word_count)}<div className="mono" style={{ fontSize: 10, color: 'var(--fg-dim)' }}>{t.original_chapter_count ? t.original_chapter_count + ' 章' : '无章标'}</div></td>
      <td>
        <span className="pill neutral" style={{ textTransform: 'uppercase' }}>{t.tier}</span>
      </td>
      <td>
        <div className="mono num" style={{ fontSize: 11.5 }}>{fmtNum(t.tokens_used)} / {fmtNum(t.tokens_cap)}</div>
        <div className={`bar ${tokenPct > 0.95 ? 'danger' : tokenPct > 0.7 ? 'warn' : 'ok'}`} style={{ marginTop: 4, width: 120 }}>
          <span style={{ width: `${Math.min(100, tokenPct * 100)}%` }} />
        </div>
      </td>
      <td>
        {t.flagged_count > 0 ? (
          <span className="pill warn">{t.flagged_count}</span>
        ) : (
          <span style={{ color: 'var(--fg-dim)' }} className="mono">—</span>
        )}
      </td>
      <td style={{ color: 'var(--fg-mute)', textAlign: 'right' }}>
        <span className="mono" style={{ opacity: 0.6 }}>→</span>
      </td>
    </tr>
  );
}

window.Dashboard = Dashboard;
