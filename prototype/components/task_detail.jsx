// Task Detail view — hero screen showing B→F pipeline
function TaskDetail({ taskId, onBack, onOpenReview, onOpenDownload }) {
  const [tick, setTick] = useState(0);
  useEffect(() => {
    const iv = setInterval(() => setTick(t => t + 1), 1200);
    return () => clearInterval(iv);
  }, []);

  const t = window.MOCK_TASKS.find(x => x.id === taskId) || window.MOCK_TASKS[0];
  const d = window.TASK_DETAIL;
  const stages = window.STAGES;

  const activeIdx = d.pipeline.findIndex(p => p.status === 'active');
  const totalTokens = d.pipeline.reduce((s, p) => s + p.tokens, 0);

  return (
    <div style={{ padding: 22, display: 'flex', flexDirection: 'column', gap: 16 }}>
      {/* Header */}
      <div style={{ display: 'flex', alignItems: 'flex-start', gap: 14 }}>
        <button className="btn ghost" onClick={onBack}>
          <span className="mono">←</span> 返回
        </button>
        <div>
          <div className="mono" style={{ fontSize: 10.5, letterSpacing: '0.12em', color: 'var(--fg-mute)', textTransform: 'uppercase' }}>
            Task · {t.id} · run {t.run_no}
          </div>
          <h1 style={{ margin: '4px 0 0', fontSize: 22, fontWeight: 600, display: 'flex', alignItems: 'center', gap: 10 }}>
            {d.book_title}
            <span className="mono" style={{ fontSize: 12, color: 'var(--fg-mute)', fontWeight: 400 }}>{d.file_name}</span>
          </h1>
          <div className="mono" style={{ fontSize: 11, color: 'var(--fg-dim)', marginTop: 4 }}>
            sha256: {d.file_hash} · {fmtWords(d.word_count)} 字 · 原始章节 1247 · tier: standard
          </div>
        </div>
        <div style={{ flex: 1 }} />
        <StatusPill status={t.status} />
        <button className="btn" onClick={onOpenReview}>章节审核 ({window.CHAPTER_STATES.filter(c => c.status !== 'pending').length}/60)</button>
        <button className="btn primary" onClick={onOpenDownload}>预览输出</button>
      </div>

      {/* Pipeline row — the hero */}
      <div className="card" style={{ padding: 16 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 14 }}>
          <div className="mono" style={{ fontSize: 10.5, letterSpacing: '0.1em', color: 'var(--fg-mute)', textTransform: 'uppercase' }}>Pipeline · B → F</div>
          <div style={{ flex: 1 }} />
          <div className="mono" style={{ fontSize: 11, color: 'var(--fg-mute)' }}>
            总耗时 00:27:14 · {fmtNum(totalTokens)} tokens
          </div>
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: 10 }}>
          {d.pipeline.map((p, i) => <StageCard key={p.key} p={p} stage={stages[i]} tick={tick} isActive={p.status === 'active'} />)}
        </div>
      </div>

      {/* 2-col body */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 360px', gap: 16, alignItems: 'start' }}>
        {/* LEFT: analysis + live feed */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="card">
            <div className="card-h">
              <span className="t">C · 骨架分析 ({d.analysis.style.length + d.analysis.framework.length} 字)</span>
              <div className="spacer" />
              <span className="pill success"><span className="dot" /> 已生成</span>
            </div>
            <div className="card-b" style={{ display: 'grid', gap: 14 }}>
              <div>
                <div className="mono" style={{ fontSize: 10, letterSpacing: '0.08em', color: 'var(--fg-mute)', textTransform: 'uppercase', marginBottom: 4 }}>风格特征</div>
                <div style={{ color: 'var(--fg-soft)', lineHeight: 1.6 }}>{d.analysis.style}</div>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 14 }}>
                <div>
                  <div className="mono" style={{ fontSize: 10, letterSpacing: '0.08em', color: 'var(--fg-mute)', textTransform: 'uppercase', marginBottom: 4 }}>故事框架</div>
                  <div style={{ color: 'var(--fg-soft)', lineHeight: 1.6 }}>{d.analysis.framework}</div>
                </div>
                <div>
                  <div className="mono" style={{ fontSize: 10, letterSpacing: '0.08em', color: 'var(--fg-mute)', textTransform: 'uppercase', marginBottom: 4 }}>人物网络</div>
                  <div style={{ color: 'var(--fg-soft)', lineHeight: 1.6 }}>{d.analysis.network}</div>
                </div>
              </div>
              <div>
                <div className="mono" style={{ fontSize: 10, letterSpacing: '0.08em', color: 'var(--fg-mute)', textTransform: 'uppercase', marginBottom: 4 }}>阶段划分</div>
                <StageDivision text={d.analysis.stages} />
              </div>
            </div>
          </div>

          <div className="card">
            <div className="card-h">
              <span className="t">E · 逐章扩写 · 实时流</span>
              <div className="spacer" />
              <span className="pill active"><span className="dot" /> STREAM</span>
              <span className="mono" style={{ fontSize: 11, color: 'var(--fg-mute)' }}>ch 38 · 组 2/2</span>
            </div>
            <div className="card-b">
              <ChapterMiniGrid tick={tick} />
            </div>
          </div>
        </div>

        {/* RIGHT: runtime detail */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="card">
            <div className="card-h"><span className="t">Runtime</span></div>
            <div className="card-b">
              <dl className="kv">
                <dt>Model Plan</dt>
                <dd>{t.model_plan} <span className="pill neutral mono" style={{ marginLeft: 6 }}>FROZEN</span></dd>
                <dt>Started</dt>
                <dd className="mono tnum" style={{ fontSize: 11.5 }}>{t.started_at}</dd>
                <dt>Elapsed</dt>
                <dd className="mono tnum" style={{ fontSize: 11.5 }}>00:27:{String(14 + (tick % 60)).padStart(2,'0')}</dd>
                <dt>Worker</dt>
                <dd className="mono">worker-2 · pid 48217</dd>
                <dt>Run</dt>
                <dd className="mono">#{t.run_no} · 手动重启 0 次</dd>
              </dl>
            </div>
            <div className="divider" />
            <div className="card-b">
              <div className="mono" style={{ fontSize: 10, letterSpacing: '0.08em', color: 'var(--fg-mute)', textTransform: 'uppercase', marginBottom: 6 }}>Token 消耗</div>
              <TokenBar t={t} />
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: 6, marginTop: 10 }}>
                {d.pipeline.map(p => (
                  <div key={p.key} style={{ textAlign: 'center' }}>
                    <div className="mono" style={{ fontSize: 9.5, color: 'var(--fg-dim)', textTransform: 'uppercase' }}>阶段 {p.key}</div>
                    <div className="mono tnum" style={{ fontSize: 12, color: p.status === 'done' ? 'var(--ok)' : p.status === 'active' ? 'var(--accent)' : 'var(--fg-dim)' }}>
                      {p.tokens ? fmtNum(p.tokens) : '—'}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="card">
            <div className="card-h"><span className="t">Quality Flags</span><div className="spacer" /><span className="mono" style={{ fontSize: 11, color: 'var(--fg-mute)' }}>{t.flagged_count}/31</span></div>
            <div className="card-b" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <FlagRow tone="warn" label="flagged 章节" value={t.flagged_count} cap={31} desc="熔断阈值 ≥31" />
              <FlagRow tone="neutral" label="降级节点卡" value={t.degraded_cards} cap={128} desc="B 阶段 JSON 解析失败" />
              <FlagRow tone="neutral" label="consistency_flag" value={t.consistency_flags} cap={60} desc="D 阶段一致性标记" />
              <FlagRow tone="neutral" label="node_card_fill" value={0} cap={60} desc="F 阶段空章回填" />
            </div>
          </div>

          <div className="card">
            <div className="card-h"><span className="t">Live Log</span></div>
            <div className="card-b" style={{ fontFamily: 'var(--font-mono)', fontSize: 10.5, lineHeight: 1.7, color: 'var(--fg-soft)', maxHeight: 220, overflow: 'auto' }}>
              <LogStream tick={tick} />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function StageCard({ p, stage, tick, isActive }) {
  const statusColor = p.status === 'done' ? 'var(--ok)' : p.status === 'active' ? 'var(--accent)' : 'var(--fg-dim)';
  const statusBg = p.status === 'done' ? 'var(--ok-bg)' : p.status === 'active' ? 'var(--accent-bg)' : 'var(--bg-elev2)';
  return (
    <div style={{
      border: `1px solid ${isActive ? 'color-mix(in oklch, var(--accent) 50%, transparent)' : 'var(--line)'}`,
      borderRadius: 6,
      background: isActive ? 'color-mix(in oklch, var(--accent) 4%, var(--bg-elev))' : 'var(--bg-elev)',
      padding: 12,
      position: 'relative',
      overflow: 'hidden',
    }}>
      {isActive && (
        <div style={{
          position: 'absolute', inset: 0, borderRadius: 6,
          boxShadow: 'inset 0 0 0 1px color-mix(in oklch, var(--accent) 40%, transparent)',
          animation: 'pulse 2s infinite',
          pointerEvents: 'none',
        }} />
      )}
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <div style={{
          width: 28, height: 28, borderRadius: 4,
          background: statusBg,
          color: statusColor,
          display: 'grid', placeItems: 'center',
          fontFamily: 'var(--font-mono)', fontWeight: 700, fontSize: 13,
        }}>{p.key}</div>
        <div>
          <div style={{ fontSize: 12.5, fontWeight: 500 }}>{stage.name}</div>
          <div className="mono" style={{ fontSize: 10, color: 'var(--fg-dim)' }}>{stage.detail}</div>
        </div>
        <div style={{ flex: 1 }} />
        {p.status === 'done' && <span className="mono" style={{ color: 'var(--ok)', fontSize: 13 }}>✓</span>}
        {p.status === 'active' && <span className="mono" style={{ color: 'var(--accent)', fontSize: 10 }}>…</span>}
      </div>
      <div className={`bar ${p.status === 'done' ? 'ok' : ''}`} style={{ marginTop: 10 }}>
        <span style={{ width: p.status === 'done' ? '100%' : p.status === 'active' ? `${58 + (tick % 6)}%` : '0%' }} />
      </div>
      <div className="mono tnum" style={{ marginTop: 8, fontSize: 10.5, color: 'var(--fg-mute)', display: 'flex', justifyContent: 'space-between' }}>
        <span>{p.started ? p.started : '—'}</span>
        <span>{p.ended ? p.ended : p.status === 'active' ? 'running' : 'pending'}</span>
      </div>
      <div style={{ marginTop: 6, fontSize: 10.5, color: 'var(--fg-soft)', lineHeight: 1.4 }}>{p.detail}</div>
    </div>
  );
}

function StageDivision({ text }) {
  const parts = text.split(' · ');
  return (
    <div style={{ display: 'flex', gap: 0, flexWrap: 'wrap', border: '1px solid var(--line)', borderRadius: 4, overflow: 'hidden' }}>
      {parts.map((p, i) => (
        <div key={i} style={{
          flex: 1,
          padding: '8px 10px',
          borderRight: i < parts.length - 1 ? '1px solid var(--line)' : 'none',
          background: i % 2 === 0 ? 'var(--bg)' : 'var(--bg-elev2)',
          textAlign: 'center',
        }}>
          <div className="mono" style={{ fontSize: 9.5, color: 'var(--fg-dim)' }}>阶段 {i + 1}</div>
          <div style={{ fontSize: 12, color: 'var(--fg)', marginTop: 2 }}>{p}</div>
        </div>
      ))}
    </div>
  );
}

function ChapterMiniGrid({ tick }) {
  const chs = window.CHAPTER_STATES;
  const keySet = new Set([6,12,18,24,30,36,42,48,54,60]);
  return (
    <div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(30, 1fr)', gap: 3 }}>
        {chs.map((c, i) => {
          let bg = 'var(--bg-elev2)';
          let color = 'var(--fg-dim)';
          if (c.status === 'done') { bg = 'var(--ok-bg)'; color = 'var(--ok)'; }
          if (c.status === 'flagged') { bg = 'var(--warn-bg)'; color = 'var(--warn)'; }
          if (c.status === 'active') { bg = 'var(--accent-bg)'; color = 'var(--accent)'; }
          const isKey = keySet.has(c.chapter);
          return (
            <div key={c.chapter} title={`第 ${c.chapter} 章 · ${c.title}`} style={{
              height: 22,
              background: bg,
              color,
              display: 'grid', placeItems: 'center',
              fontFamily: 'var(--font-mono)',
              fontSize: 9.5,
              borderRadius: 2,
              border: isKey ? `1px solid ${color}` : 'none',
              cursor: 'pointer',
              animation: c.status === 'active' ? 'pulse 1s infinite' : '',
            }}>{c.chapter}</div>
          );
        })}
      </div>
      <div style={{ display: 'flex', gap: 14, fontSize: 10.5, color: 'var(--fg-mute)', marginTop: 10 }}>
        <span className="mono"><span style={{ display: 'inline-block', width: 8, height: 8, background: 'var(--ok)', marginRight: 5, borderRadius: 1, verticalAlign: 'middle' }} />done</span>
        <span className="mono"><span style={{ display: 'inline-block', width: 8, height: 8, background: 'var(--accent)', marginRight: 5, borderRadius: 1, verticalAlign: 'middle' }} />active</span>
        <span className="mono"><span style={{ display: 'inline-block', width: 8, height: 8, background: 'var(--warn)', marginRight: 5, borderRadius: 1, verticalAlign: 'middle' }} />flagged</span>
        <span className="mono"><span style={{ display: 'inline-block', width: 8, height: 8, border: '1px solid var(--fg-mute)', marginRight: 5, borderRadius: 1, verticalAlign: 'middle' }} />关键转折章</span>
        <span style={{ flex: 1 }} />
        <span className="mono">{window.CHAPTER_STATES.filter(c => c.status === 'done').length + window.CHAPTER_STATES.filter(c => c.status === 'flagged').length}/60</span>
      </div>
    </div>
  );
}

function TokenBar({ t }) {
  const p = Math.min(1, t.tokens_used / t.tokens_cap);
  const tone = p > 0.9 ? 'danger' : p > 0.7 ? 'warn' : '';
  return (
    <div>
      <div className={`bar ${tone}`} style={{ height: 8 }}>
        <span style={{ width: `${p * 100}%` }} />
      </div>
      <div className="mono tnum" style={{ display: 'flex', justifyContent: 'space-between', marginTop: 4, fontSize: 11, color: 'var(--fg-mute)' }}>
        <span>{fmtNum(t.tokens_used)}</span>
        <span>{Math.round(p * 100)}% · cap {fmtNum(t.tokens_cap)}</span>
      </div>
    </div>
  );
}

function FlagRow({ tone, label, value, cap, desc }) {
  const color = tone === 'warn' ? 'var(--warn)' : tone === 'danger' ? 'var(--danger)' : value > 0 ? 'var(--accent)' : 'var(--fg-soft)';
  return (
    <div style={{ display: 'grid', gridTemplateColumns: '1fr auto', gap: 4, padding: '6px 0', borderBottom: '1px dashed var(--line-soft)' }}>
      <div>
        <div style={{ fontSize: 12 }}>{label}</div>
        <div className="mono" style={{ fontSize: 10, color: 'var(--fg-dim)', marginTop: 2 }}>{desc}</div>
      </div>
      <div className="mono tnum" style={{ fontSize: 15, color, alignSelf: 'center' }}>
        {value}<span style={{ color: 'var(--fg-dim)', fontSize: 11 }}> / {cap}</span>
      </div>
    </div>
  );
}

const LOG_LINES = [
  { t: '10:08:41', lvl: 'INFO', stage: 'E', msg: 'ch=38 start · beat loaded · injecting 2 anchors' },
  { t: '10:08:43', lvl: 'DEBUG', stage: 'E', msg: 'source_node_cards=2 · total_raw=4820 tokens, under 40% cap' },
  { t: '10:08:45', lvl: 'INFO', stage: 'E', msg: 'claude-sonnet-4.5 · streaming · 0.62 tok/s' },
  { t: '10:08:49', lvl: 'DEBUG', stage: 'E', msg: 'ch=37 committed · wc=312 · jieba ok · whitelist pass' },
  { t: '10:08:50', lvl: 'INFO', stage: 'E', msg: 'ch=37 status=done · is_active=true · version=1' },
  { t: '10:08:55', lvl: 'WARN', stage: 'E', msg: 'ch=31 retry_1 · placeholder_beat detected · continuing' },
  { t: '10:09:02', lvl: 'INFO', stage: 'E', msg: 'e_group_done advance check · group 2/2 at 8/30' },
  { t: '10:09:11', lvl: 'DEBUG', stage: '—', msg: 'bucket tokens: anthropic TPM 82/200, queue depth 0' },
];

function LogStream({ tick }) {
  const lines = LOG_LINES.slice(0, 3 + ((tick + 5) % 5));
  const color = (lvl) => lvl === 'WARN' ? 'var(--warn)' : lvl === 'ERROR' ? 'var(--danger)' : lvl === 'DEBUG' ? 'var(--fg-dim)' : 'var(--info)';
  return (
    <div>
      {lines.map((l, i) => (
        <div key={i} style={{ display: 'grid', gridTemplateColumns: '64px 44px 22px 1fr', gap: 6, opacity: i === lines.length - 1 ? 0.7 : 1 }}>
          <span style={{ color: 'var(--fg-dim)' }}>{l.t}</span>
          <span style={{ color: color(l.lvl) }}>{l.lvl}</span>
          <span style={{ color: 'var(--fg-mute)' }}>{l.stage}</span>
          <span>{l.msg}</span>
        </div>
      ))}
      <div style={{ color: 'var(--accent)' }}>
        <span style={{ color: 'var(--fg-dim)' }}>10:09:{String(15 + (tick % 40)).padStart(2,'0')}</span>{'  '}
        <span style={{ color: 'var(--accent)' }}>INFO</span>{'  '}ch=38 streaming… ▌
      </div>
    </div>
  );
}

window.TaskDetail = TaskDetail;
