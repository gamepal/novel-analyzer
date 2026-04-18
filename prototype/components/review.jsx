// Chapter Review — 60-chapter grid + version compare drawer
function ChapterReview({ taskId, onBack }) {
  const [selectedCh, setSelectedCh] = useState(22);
  const [activeVersion, setActiveVersion] = useState('v1');
  const [filter, setFilter] = useState('all');

  const chapters = window.CHAPTER_STATES;
  const cur = chapters.find(c => c.chapter === selectedCh);
  const t = window.MOCK_TASKS[0];

  const filtered = useMemo(() => {
    if (filter === 'flagged') return chapters.filter(c => c.status === 'flagged');
    if (filter === 'key') return chapters.filter(c => c.is_key);
    if (filter === 'done') return chapters.filter(c => c.status === 'done');
    return chapters;
  }, [filter, chapters]);

  const stats = useMemo(() => ({
    done: chapters.filter(c => c.status === 'done').length,
    flagged: chapters.filter(c => c.status === 'flagged').length,
    active: chapters.filter(c => c.status === 'active').length,
    pending: chapters.filter(c => c.status === 'pending').length,
  }), [chapters]);

  return (
    <div style={{ padding: 22, display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div style={{ display: 'flex', alignItems: 'flex-start', gap: 14 }}>
        <button className="btn ghost" onClick={onBack}><span className="mono">←</span> 返回任务</button>
        <div>
          <div className="mono" style={{ fontSize: 10.5, letterSpacing: '0.12em', color: 'var(--fg-mute)', textTransform: 'uppercase' }}>Task · tsk_a7f2e1 / Chapter Review</div>
          <h1 style={{ margin: '4px 0 0', fontSize: 22, fontWeight: 600 }}>剑主天下 · 章节审核</h1>
          <div className="mono" style={{ fontSize: 11, color: 'var(--fg-dim)', marginTop: 4 }}>60 章硬约束 · is_active 版本锁定 · 采用 / 回滚写入 audit_logs</div>
        </div>
        <div style={{ flex: 1 }} />
        <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
          <span className="pill success" style={{ fontSize: 10.5 }}><span className="dot" />{stats.done} done</span>
          <span className="pill warn" style={{ fontSize: 10.5 }}><span className="dot" />{stats.flagged} flagged</span>
          <span className="pill active" style={{ fontSize: 10.5 }}><span className="dot" />{stats.active} active</span>
          <span className="pill neutral" style={{ fontSize: 10.5 }}><span className="dot" />{stats.pending} pending</span>
        </div>
      </div>

      {/* filter bar */}
      <div style={{ display: 'flex', gap: 14, alignItems: 'center' }}>
        <div style={{ display: 'flex', gap: 2, background: 'var(--bg-elev)', border: '1px solid var(--line)', borderRadius: 4, padding: 2 }}>
          {[['all', '全部 60'], ['flagged', 'flagged'], ['key', '关键转折 10'], ['done', 'done']].map(([k, l]) => (
            <button key={k} className="btn ghost sm"
              onClick={() => setFilter(k)}
              style={{
                background: filter === k ? 'var(--bg-hover)' : 'transparent',
                color: filter === k ? 'var(--fg)' : 'var(--fg-mute)',
                border: 'none',
              }}>{l}</button>
          ))}
        </div>
        <div style={{ flex: 1 }} />
        <span className="mono" style={{ fontSize: 11, color: 'var(--fg-dim)' }}>共显示 {filtered.length} 章</span>
      </div>

      {/* Big layout */}
      <div style={{ display: 'grid', gridTemplateColumns: '300px 1fr', gap: 16, alignItems: 'start' }}>
        {/* Left: chapter list */}
        <div className="card" style={{ overflow: 'hidden', maxHeight: '70vh', display: 'flex', flexDirection: 'column' }}>
          <div className="card-h"><span className="t">Chapters · {filtered.length}</span></div>
          <div style={{ overflow: 'auto', flex: 1 }}>
            {filtered.map(c => <ChapterListItem key={c.chapter} c={c} selected={c.chapter === selectedCh} onClick={() => setSelectedCh(c.chapter)} />)}
          </div>
        </div>

        {/* Right: inspector */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <BeatSheetCard cur={cur} />

          <div className="card">
            <div className="card-h">
              <span className="t">第 {String(cur.chapter).padStart(2,'0')} 章 · {cur.title}</span>
              <div className="spacer" />
              <div style={{ display: 'flex', gap: 4, alignItems: 'center' }}>
                <VersionSwitcher active={activeVersion} onChange={setActiveVersion} current={cur} />
                <button className="btn sm" onClick={() => setActiveVersion('diff')}>并排对比</button>
                <button className="btn sm">重生成</button>
              </div>
            </div>
            <div className="card-b">
              {activeVersion === 'diff' ? (
                <SideBySide />
              ) : (
                <SingleVersion version={activeVersion} cur={cur} />
              )}
            </div>
            <div className="divider" />
            <div className="card-b" style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
              <span className="mono" style={{ fontSize: 11, color: 'var(--fg-mute)' }}>
                字数 {activeVersion === 'v2' ? 336 : 288} · 白名单通过 · {cur.flag_reason.length > 0 ? cur.flag_reason.join(' · ') : '无标记'}
              </span>
              <div style={{ flex: 1 }} />
              {activeVersion === 'v2' && (
                <>
                  <button className="btn sm">回滚至 v1</button>
                  <button className="btn sm primary">采用 v2 为 is_active</button>
                </>
              )}
              {activeVersion === 'v1' && cur.version > 1 && (
                <button className="btn sm">切换至 v2</button>
              )}
            </div>
          </div>

          {/* Audit log */}
          <div className="card">
            <div className="card-h"><span className="t">Audit · 第 {cur.chapter} 章</span></div>
            <div className="card-b">
              <AuditLog />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function ChapterListItem({ c, selected, onClick }) {
  let dotColor = 'var(--fg-dim)';
  if (c.status === 'done') dotColor = 'var(--ok)';
  if (c.status === 'flagged') dotColor = 'var(--warn)';
  if (c.status === 'active') dotColor = 'var(--accent)';
  return (
    <div
      onClick={onClick}
      style={{
        display: 'grid',
        gridTemplateColumns: '14px 36px 1fr auto',
        gap: 10,
        padding: '8px 14px',
        borderBottom: '1px solid var(--line-soft)',
        cursor: 'pointer',
        background: selected ? 'var(--bg-elev2)' : 'transparent',
        alignItems: 'center',
      }}>
      <span style={{ width: 6, height: 6, borderRadius: '50%', background: dotColor, boxShadow: c.status === 'active' ? `0 0 6px ${dotColor}` : 'none' }} />
      <span className="mono tnum" style={{ fontSize: 11, color: c.is_key ? 'var(--accent)' : 'var(--fg-mute)', fontWeight: c.is_key ? 600 : 400 }}>
        {String(c.chapter).padStart(2,'0')}{c.is_key ? '★' : ''}
      </span>
      <div style={{ minWidth: 0 }}>
        <div style={{ fontSize: 12.5, color: 'var(--fg)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{c.title}</div>
        <div className="mono" style={{ fontSize: 10, color: 'var(--fg-dim)', marginTop: 1 }}>
          {c.word_count}字{c.version > 1 ? ` · v${c.version}` : ''}{c.flag_reason.length > 0 ? ' · ' + c.flag_reason[0] : ''}
        </div>
      </div>
      {c.flag_reason.length > 0 && <span className="pill warn" style={{ fontSize: 9.5, padding: '1px 5px' }}>FLAG</span>}
    </div>
  );
}

function BeatSheetCard({ cur }) {
  const isFeatured = cur.chapter === 22;
  const bs = window.BEAT_SAMPLE;
  return (
    <div className="card">
      <div className="card-h">
        <span className="t">Beat Sheet · D 阶段锚点</span>
        <div className="spacer" />
        {cur.consistency_flag && <span className="pill warn"><span className="dot" />consistency_flag</span>}
        <span className="mono" style={{ fontSize: 10.5, color: 'var(--fg-mute)' }}>源节点卡 2 张</span>
      </div>
      <div className="card-b" style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 12 }}>
        <BeatField label="title" v={isFeatured ? bs.title : cur.title} />
        <BeatField label="goal" v={isFeatured ? bs.goal : '—'} wide />
        <BeatField label="input_state" v={isFeatured ? bs.input_state : '—'} wide />
        <BeatField label="output_state" v={isFeatured ? bs.output_state : '—'} wide />
      </div>
    </div>
  );
}

function BeatField({ label, v, wide }) {
  return (
    <div style={{ gridColumn: wide ? 'span 1' : 'span 1' }}>
      <div className="mono" style={{ fontSize: 9.5, letterSpacing: '0.08em', color: 'var(--fg-mute)', textTransform: 'uppercase', marginBottom: 4 }}>{label}</div>
      <div style={{ fontSize: 12, color: 'var(--fg-soft)', lineHeight: 1.5 }}>{v}</div>
    </div>
  );
}

function VersionSwitcher({ active, onChange, current }) {
  return (
    <div className="seg" style={{ fontSize: 11 }}>
      <button className={active === 'v1' ? 'on' : ''} onClick={() => onChange('v1')}>v1 {current.version === 1 ? '· is_active' : ''}</button>
      {current.version > 1 && <button className={active === 'v2' ? 'on' : ''} onClick={() => onChange('v2')}>v2 · new</button>}
    </div>
  );
}

function SingleVersion({ version, cur }) {
  const isFeatured = cur.chapter === 22;
  const content = isFeatured
    ? (version === 'v1' ? window.CHAPTER_CONTENT_V1 : window.CHAPTER_CONTENT_V2)
    : (cur.status === 'pending' ? '（本章尚未生成）' : (cur.status === 'active' ? '正在生成…' : '本章梗概正文（未在示例中提供具体内容）。实际页面会渲染来自 chapter_versions.content 的文本。'));

  return (
    <div style={{ fontSize: 13, lineHeight: 1.75, color: 'var(--fg)', maxHeight: 340, overflow: 'auto', padding: '4px 2px', whiteSpace: 'pre-wrap' }}>
      {content}
    </div>
  );
}

function SideBySide() {
  return (
    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
      <div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
          <span className="pill success" style={{ fontSize: 10 }}>v1 · is_active</span>
          <span className="mono" style={{ fontSize: 10.5, color: 'var(--fg-mute)' }}>288字 · auto · 09:41</span>
        </div>
        <div style={{ fontSize: 12.5, lineHeight: 1.7, color: 'var(--fg-soft)', background: 'var(--bg)', border: '1px solid var(--line-soft)', borderRadius: 4, padding: 12, maxHeight: 320, overflow: 'auto', whiteSpace: 'pre-wrap' }}>
          {window.CHAPTER_CONTENT_V1}
        </div>
      </div>
      <div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
          <span className="pill warn" style={{ fontSize: 10 }}>v2 · 待采用</span>
          <span className="mono" style={{ fontSize: 10.5, color: 'var(--fg-mute)' }}>336字 · manual · 10:02</span>
        </div>
        <div style={{ fontSize: 12.5, lineHeight: 1.7, color: 'var(--fg)', background: 'color-mix(in oklch, var(--accent) 4%, var(--bg))', border: '1px solid color-mix(in oklch, var(--accent) 30%, transparent)', borderRadius: 4, padding: 12, maxHeight: 320, overflow: 'auto', whiteSpace: 'pre-wrap' }}>
          {window.CHAPTER_CONTENT_V2}
        </div>
      </div>
    </div>
  );
}

function AuditLog() {
  const rows = [
    { t: '10:02:41', who: 'ops.wang', act: 'regenerate', from: 1, to: 2, remark: '人物动机需要更克制' },
    { t: '09:41:18', who: 'system', act: 'auto-generate', from: null, to: 1, remark: 'E 阶段首版' },
    { t: '09:41:19', who: 'system', act: 'consistency_flag', from: null, to: null, remark: '与第 21 章 output_state 人物冲突' },
  ];
  return (
    <table className="tbl" style={{ fontSize: 11.5 }}>
      <thead><tr><th>时间</th><th>操作</th><th>操作者</th><th>v</th><th>备注</th></tr></thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i} style={{ cursor: 'default' }} onClick={e => e.stopPropagation()}>
            <td className="mono">{r.t}</td>
            <td><span className="pill neutral" style={{ fontSize: 10 }}>{r.act}</span></td>
            <td className="mono">{r.who}</td>
            <td className="mono">{r.from ?? '—'} → {r.to ?? '—'}</td>
            <td style={{ color: 'var(--fg-mute)' }}>{r.remark}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

window.ChapterReview = ChapterReview;
