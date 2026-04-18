// App root — routing, Tweaks panel
const TWEAK_DEFAULTS = /*EDITMODE-BEGIN*/{
  "density": "comfortable",
  "accentHue": 70,
  "showGrid": true,
  "simulate": true
}/*EDITMODE-END*/;

function App() {
  const initial = (() => {
    try { return localStorage.getItem('noe_route') || 'detail'; } catch { return 'detail'; }
  })();
  const [route, setRoute] = useState(initial);
  const [taskId, setTaskId] = useState('tsk_a7f2e1');
  const [tweaks, setTweaks] = useState(TWEAK_DEFAULTS);
  const [tweaksOpen, setTweaksOpen] = useState(false);

  useEffect(() => {
    try { localStorage.setItem('noe_route', route); } catch {}
  }, [route]);

  // Apply tweaks
  useEffect(() => {
    const root = document.documentElement;
    root.style.setProperty('--accent', `oklch(0.78 0.13 ${tweaks.accentHue})`);
    root.style.setProperty('--accent-bg', `oklch(0.30 0.08 ${tweaks.accentHue})`);
    if (tweaks.density === 'compact') {
      root.style.setProperty('--fs', '12px');
    }
  }, [tweaks]);

  // Tweaks host protocol
  useEffect(() => {
    function onMsg(e) {
      const d = e.data || {};
      if (d.type === '__activate_edit_mode') setTweaksOpen(true);
      if (d.type === '__deactivate_edit_mode') setTweaksOpen(false);
    }
    window.addEventListener('message', onMsg);
    try { window.parent.postMessage({ type: '__edit_mode_available' }, '*'); } catch {}
    return () => window.removeEventListener('message', onMsg);
  }, []);

  const setTweak = (k, v) => {
    const next = { ...tweaks, [k]: v };
    setTweaks(next);
    try { window.parent.postMessage({ type: '__edit_mode_set_keys', edits: { [k]: v } }, '*'); } catch {}
  };

  const openTask = (id) => { setTaskId(id); setRoute('detail'); };

  const crumbs = {
    dashboard: ['Workspace', '任务总览'],
    detail: ['Workspace', '任务总览', 'tsk_a7f2e1'],
    review: ['Workspace', '任务总览', 'tsk_a7f2e1', '章节审核'],
    download: ['Workspace', '任务总览', 'tsk_a7f2e1', '预览输出'],
    upload: ['Workspace', '上传任务'],
    completion: ['Workspace', '完成报告'],
    plans: ['Admin', '模型方案'],
    users: ['Admin', '用户管理'],
    audit: ['Admin', '审计日志'],
  }[route] || ['Workspace'];

  let view;
  if (route === 'dashboard') view = <Dashboard onOpenTask={openTask} />;
  else if (route === 'detail') view = <TaskDetail taskId={taskId} onBack={() => setRoute('dashboard')} onOpenReview={() => setRoute('review')} onOpenDownload={() => setRoute('download')} />;
  else if (route === 'review') view = <ChapterReview taskId={taskId} onBack={() => setRoute('detail')} />;
  else if (route === 'download') view = <DownloadPreview onBack={() => setRoute('detail')} />;
  else if (route === 'upload') view = <UploadView onBack={() => setRoute('dashboard')} />;
  else if (route === 'completion') view = <CompletionReport onBack={() => setRoute('dashboard')} />;
  else if (route === 'plans') view = <AdminPlans onBack={() => setRoute('dashboard')} />;
  else view = <div style={{ padding: 40, color: 'var(--fg-mute)' }}>（该管理员页面为占位）</div>;

  return (
    <div className="app" data-screen-label={route}>
      <Topbar route={route} crumbs={crumbs} />
      <Sidebar route={route} onNav={setRoute} />
      <main className="main">{view}</main>
      {tweaksOpen && <TweaksPanel tweaks={tweaks} onChange={setTweak} onClose={() => setTweaksOpen(false)} />}
    </div>
  );
}

function TweaksPanel({ tweaks, onChange, onClose }) {
  return (
    <div className="tweaks">
      <div className="h">Tweaks <span className="x" onClick={onClose}>×</span></div>
      <div className="b">
        <div className="grp">
          <label>强调色 (hue {tweaks.accentHue}°)</label>
          <input type="range" min="0" max="360" value={tweaks.accentHue}
            onChange={e => onChange('accentHue', parseInt(e.target.value))}
            style={{ width: '100%', accentColor: 'var(--accent)' }} />
          <div style={{ display: 'flex', gap: 4, marginTop: 6 }}>
            {[[30,'朱'],[70,'琥珀'],[155,'松绿'],[230,'靛'],[305,'紫']].map(([h,n]) => (
              <button key={h} className="btn sm" onClick={() => onChange('accentHue', h)}
                style={{ flex: 1, padding: '3px 0', borderColor: tweaks.accentHue === h ? `oklch(0.78 0.13 ${h})` : 'var(--line)' }}>
                <span style={{ display: 'inline-block', width: 8, height: 8, borderRadius: '50%', background: `oklch(0.78 0.13 ${h})`, marginRight: 4, verticalAlign: 'middle' }} />
                {n}
              </button>
            ))}
          </div>
        </div>
        <div className="grp">
          <label>信息密度</label>
          <div className="seg">
            <button className={tweaks.density === 'comfortable' ? 'on' : ''} onClick={() => onChange('density', 'comfortable')}>宽松</button>
            <button className={tweaks.density === 'compact' ? 'on' : ''} onClick={() => onChange('density', 'compact')}>紧凑</button>
          </div>
        </div>
        <div className="grp">
          <label>实时模拟</label>
          <div className="seg">
            <button className={tweaks.simulate ? 'on' : ''} onClick={() => onChange('simulate', true)}>开</button>
            <button className={!tweaks.simulate ? 'on' : ''} onClick={() => onChange('simulate', false)}>关</button>
          </div>
        </div>
        <div style={{ fontSize: 10.5, color: 'var(--fg-dim)', borderTop: '1px solid var(--line)', paddingTop: 8, fontFamily: 'var(--font-mono)' }}>
          route: {(typeof window !== 'undefined' && localStorage.getItem('noe_route')) || 'dashboard'}
        </div>
      </div>
    </div>
  );
}

ReactDOM.createRoot(document.getElementById('root')).render(<App />);
