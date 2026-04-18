// Remaining views: Upload, Completion report, Download preview, Admin model plans
function UploadView({ onBack }) {
  const [files, setFiles] = useState([
    { name: '江湖夜雨十年灯.txt', size: '1.8 MB', hash: 'e8a2c14b', words: 287400, dup: false, tier: 'standard' },
    { name: '小城食事.txt', size: '0.4 MB', hash: 'f17b9d02', words: 42180, dup: false, tier: 'short' },
    { name: '剑主天下.txt', size: '4.2 MB', hash: 'a7f2e193', words: 842103, dup: true, tier: 'standard' },
  ]);

  return (
    <div style={{ padding: 22, display: 'flex', flexDirection: 'column', gap: 16, maxWidth: 900 }}>
      <div>
        <button className="btn ghost" onClick={onBack}><span className="mono">←</span> 返回</button>
        <div className="mono" style={{ fontSize: 10.5, letterSpacing: '0.12em', color: 'var(--fg-mute)', textTransform: 'uppercase', marginTop: 10 }}>Workspace / Upload</div>
        <h1 style={{ margin: '4px 0 0', fontSize: 22, fontWeight: 600 }}>上传任务</h1>
        <div style={{ fontSize: 12, color: 'var(--fg-mute)', marginTop: 4 }}>TXT 单文件 ≤ 5MB · 5,000–1,000,000 字 · UTF-8 自动转码 · 模型方案启动后冻结</div>
      </div>

      <div className="card" style={{ padding: 30, borderStyle: 'dashed', textAlign: 'center' }}>
        <div className="mono" style={{ fontSize: 28, color: 'var(--fg-mute)' }}>↥</div>
        <div style={{ fontSize: 14, marginTop: 8 }}>拖拽 TXT 到此处，或 <span style={{ color: 'var(--accent)', cursor: 'pointer' }}>点击选择</span></div>
        <div className="mono" style={{ fontSize: 11, color: 'var(--fg-dim)', marginTop: 6 }}>多文件支持 · 相同 SHA-256 视为重复</div>
      </div>

      <div className="card">
        <div className="card-h"><span className="t">预检队列 · {files.length}</span><div className="spacer" /><span className="mono" style={{ fontSize: 11, color: 'var(--fg-mute)' }}>通过 2 · 重复 1</span></div>
        <div>
          {files.map((f, i) => (
            <div key={i} style={{ display: 'grid', gridTemplateColumns: '1fr 100px 100px 80px 110px', gap: 12, padding: '12px 14px', borderBottom: i < files.length - 1 ? '1px solid var(--line-soft)' : 'none', alignItems: 'center' }}>
              <div>
                <div style={{ fontSize: 13 }}>{f.name}</div>
                <div className="mono" style={{ fontSize: 10.5, color: 'var(--fg-dim)', marginTop: 2 }}>sha:{f.hash} · {f.size}</div>
              </div>
              <span className="mono num">{fmtWords(f.words)}</span>
              <span className="pill neutral" style={{ textTransform: 'uppercase' }}>{f.tier}</span>
              {f.dup ? <span className="pill warn">重复</span> : <span className="pill success"><span className="dot" />通过</span>}
              <span className="mono" style={{ fontSize: 11, color: 'var(--fg-mute)', textAlign: 'right' }}>{f.dup ? '覆盖/跳过' : '就绪'}</span>
            </div>
          ))}
        </div>
      </div>

      <div className="card">
        <div className="card-h"><span className="t">模型方案 (启动后冻结)</span></div>
        <div className="card-b" style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 10 }}>
          {[
            { name: 'Claude-Sonnet 主方案', b: 'claude-sonnet-4.5', cd: 'claude-sonnet-4.5', e: 'claude-haiku-4.5', selected: true },
            { name: 'Moonshot 混合', b: 'moonshot-v2-128k', cd: 'moonshot-v2-32k', e: 'moonshot-v2-32k', selected: false },
            { name: 'Gemini 长窗口', b: 'gemini-2.5-pro', cd: 'gemini-2.5-flash', e: 'gemini-2.5-flash', selected: false },
          ].map((p, i) => (
            <div key={i} style={{
              padding: 12,
              border: `1px solid ${p.selected ? 'color-mix(in oklch, var(--accent) 50%, transparent)' : 'var(--line)'}`,
              borderRadius: 5,
              background: p.selected ? 'color-mix(in oklch, var(--accent) 5%, var(--bg))' : 'var(--bg)',
              cursor: 'pointer',
            }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <span style={{ width: 12, height: 12, borderRadius: '50%', border: '2px solid var(--accent)', background: p.selected ? 'var(--accent)' : 'transparent' }} />
                <strong style={{ fontSize: 13 }}>{p.name}</strong>
              </div>
              <dl className="kv" style={{ marginTop: 10 }}>
                <dt>B</dt><dd className="mono" style={{ fontSize: 11 }}>{p.b}</dd>
                <dt>C/D</dt><dd className="mono" style={{ fontSize: 11 }}>{p.cd}</dd>
                <dt>E</dt><dd className="mono" style={{ fontSize: 11 }}>{p.e}</dd>
              </dl>
            </div>
          ))}
        </div>
      </div>

      <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
        <button className="btn">取消</button>
        <button className="btn primary">启动 2 个任务</button>
      </div>
    </div>
  );
}

function CompletionReport({ onBack }) {
  const t = window.MOCK_TASKS[2]; // DONE one
  return (
    <div style={{ padding: 22, display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div style={{ display: 'flex', gap: 14, alignItems: 'flex-start' }}>
        <button className="btn ghost" onClick={onBack}><span className="mono">←</span> 返回</button>
        <div>
          <div className="mono" style={{ fontSize: 10.5, letterSpacing: '0.12em', color: 'var(--fg-mute)', textTransform: 'uppercase' }}>Completion Report · {t.id}</div>
          <h1 style={{ margin: '4px 0 0', fontSize: 22, fontWeight: 600 }}>星海浮屠录 · 质量报告</h1>
          <div className="mono" style={{ fontSize: 11, color: 'var(--fg-dim)', marginTop: 4 }}>完成 2026-04-18 07:33:12 · 耗时 03:13:11 · 质量 DONE</div>
        </div>
        <div style={{ flex: 1 }} />
        <StatusPill status={t.status} />
        <button className="btn primary">下载 outline_20260418.txt</button>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr 1fr', gap: 12 }}>
        <Kpi label="原始 / 输出字数" value="62.3万 → 2.8万" sub="压缩率 95.5%" tone="neutral" />
        <Kpi label="原始 / 输出章节" value="892 → 60" sub="映射比 14.9:1" tone="neutral" />
        <Kpi label="Token 消耗" value="1.52M" sub="76% of cap 2.0M" tone="success" />
        <Kpi label="flagged / 降级" value="0 / 0" sub="全部通过校验" tone="success" />
      </div>

      <div className="card">
        <div className="card-h"><span className="t">阶段分布</span></div>
        <div className="card-b">
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: 12 }}>
            {[
              ['B','层级摘要', '00:14:12', 412000, 'claude-sonnet-4.5'],
              ['C','骨架重构', '00:05:22', 187200, 'claude-sonnet-4.5'],
              ['D','Beat Sheet', '00:06:47', 231400, 'claude-sonnet-4.5'],
              ['E','逐章扩写', '02:46:30', 690200, 'claude-haiku-4.5'],
              ['F','封装', '00:00:20', 0, '—'],
            ].map(([k, name, dur, tok, model]) => (
              <div key={k} style={{ padding: 10, background: 'var(--bg)', border: '1px solid var(--line-soft)', borderRadius: 4 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <span className="mono" style={{ background: 'var(--ok-bg)', color: 'var(--ok)', padding: '1px 6px', borderRadius: 3, fontSize: 11, fontWeight: 700 }}>{k}</span>
                  <span style={{ fontSize: 12 }}>{name}</span>
                </div>
                <div className="mono tnum" style={{ fontSize: 16, marginTop: 8 }}>{dur}</div>
                <div className="mono" style={{ fontSize: 10, color: 'var(--fg-mute)' }}>{fmtNum(tok)} tokens · {model}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

function DownloadPreview({ onBack }) {
  return (
    <div style={{ padding: 22, display: 'flex', flexDirection: 'column', gap: 16, maxWidth: 900 }}>
      <div style={{ display: 'flex', gap: 14, alignItems: 'flex-start' }}>
        <button className="btn ghost" onClick={onBack}><span className="mono">←</span> 返回</button>
        <div>
          <div className="mono" style={{ fontSize: 10.5, letterSpacing: '0.12em', color: 'var(--fg-mute)', textTransform: 'uppercase' }}>Download F · read-only 即时封装</div>
          <h1 style={{ margin: '4px 0 0', fontSize: 22, fontWeight: 600 }}>剑主天下_outline_20260418.txt</h1>
          <div className="mono" style={{ fontSize: 11, color: 'var(--fg-dim)', marginTop: 4 }}>当前 is_active 版本 · 无 Markdown · ──── 分隔 · 22,840 字</div>
        </div>
        <div style={{ flex: 1 }} />
        <button className="btn">复制内容</button>
        <button className="btn primary">下载 .txt</button>
      </div>
      <div className="card" style={{ padding: 0 }}>
        <div style={{ display: 'flex', alignItems: 'center', padding: '8px 14px', borderBottom: '1px solid var(--line)', background: 'var(--bg-elev2)' }}>
          <span className="mono" style={{ fontSize: 10.5, letterSpacing: '0.08em', color: 'var(--fg-mute)', textTransform: 'uppercase' }}>PREVIEW · plain text</span>
          <div style={{ flex: 1 }} />
          <span className="mono" style={{ fontSize: 10.5, color: 'var(--fg-dim)' }}>UTF-8 · LF · 60 章</span>
        </div>
        <pre style={{ margin: 0, padding: 18, fontFamily: 'var(--font-mono)', fontSize: 12.5, lineHeight: 1.7, color: 'var(--fg-soft)', whiteSpace: 'pre-wrap', maxHeight: '65vh', overflow: 'auto' }}>
{window.DOWNLOAD_PREVIEW}
        </pre>
      </div>
    </div>
  );
}

function AdminPlans({ onBack }) {
  return (
    <div style={{ padding: 22, display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div>
        <button className="btn ghost" onClick={onBack}><span className="mono">←</span> 返回</button>
        <div className="mono" style={{ fontSize: 10.5, letterSpacing: '0.12em', color: 'var(--fg-mute)', textTransform: 'uppercase', marginTop: 10 }}>Admin / Model Plans</div>
        <h1 style={{ margin: '4px 0 0', fontSize: 22, fontWeight: 600 }}>模型方案</h1>
      </div>
      <div className="card">
        <table className="tbl">
          <thead><tr><th>Plan</th><th>B 主 / 兜底</th><th>C·D 主 / 兜底</th><th>E 主 / 兜底</th><th>Active</th><th>引用任务</th><th></th></tr></thead>
          <tbody>
            {[
              ['Claude-Sonnet 主方案', 'claude-sonnet-4.5 / haiku-4.5', 'claude-sonnet-4.5 / —', 'claude-haiku-4.5 / sonnet-4.5', true, 134],
              ['Moonshot 混合', 'moonshot-v2-128k / —', 'moonshot-v2-32k / claude-haiku', 'moonshot-v2-32k / —', true, 48],
              ['Gemini 长窗口', 'gemini-2.5-pro / —', 'gemini-2.5-flash / —', 'gemini-2.5-flash / claude-haiku', true, 21],
              ['Haiku 成本方案', 'claude-haiku-4.5 / —', 'claude-haiku-4.5 / sonnet-4.5', 'claude-haiku-4.5 / —', false, 0],
            ].map((r, i) => (
              <tr key={i} style={{ cursor: 'default' }} onClick={e => e.stopPropagation()}>
                <td>{r[0]}</td>
                <td className="mono" style={{ fontSize: 11 }}>{r[1]}</td>
                <td className="mono" style={{ fontSize: 11 }}>{r[2]}</td>
                <td className="mono" style={{ fontSize: 11 }}>{r[3]}</td>
                <td>{r[4] ? <span className="pill success"><span className="dot" />ACTIVE</span> : <span className="pill neutral">DRAFT</span>}</td>
                <td className="mono tnum">{r[5]}</td>
                <td><button className="btn sm">编辑</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

Object.assign(window, { UploadView, CompletionReport, DownloadPreview, AdminPlans });
