import { useState } from "react";

const T = {
  bg: "#F7F5F2", bgCard: "#FFFFFF", bgHover: "#F0EDE8", bgInput: "#FFFFFF",
  border: "#E4DFD7", borderFocus: "#B8860B",
  gold: "#996B1F", goldLight: "#B8860B", goldBg: "rgba(153,107,31,0.06)",
  text: "#2C2520", textDim: "#7A7268", textMuted: "#AEA89E",
  green: "#2D7A3A", greenBg: "rgba(45,122,58,0.08)",
  amber: "#A16207", amberBg: "rgba(161,98,7,0.08)",
  red: "#BE3A3A", redBg: "rgba(190,58,58,0.07)",
  blue: "#2563A0", blueBg: "rgba(37,99,160,0.07)",
  purple: "#7C3AED",
  shadow: "0 1px 3px rgba(44,37,32,0.06), 0 0 0 1px rgba(228,223,215,0.6)",
  shadowLg: "0 8px 30px rgba(44,37,32,0.1), 0 0 0 1px rgba(228,223,215,0.5)",
};

const STATUS = {
  DONE: { label: "已完成", color: T.green, bg: T.greenBg },
  DONE_DEGRADED: { label: "待审核", color: T.amber, bg: T.amberBg },
  PROCESSING_B: { label: "摘要中", color: T.blue, bg: T.blueBg },
  PROCESSING_C: { label: "骨架重构", color: T.blue, bg: T.blueBg },
  PROCESSING_D: { label: "Beat Sheet", color: T.blue, bg: T.blueBg },
  PROCESSING_E: { label: "扩写中", color: T.blue, bg: T.blueBg },
  PROCESSING_F: { label: "封装中", color: T.blue, bg: T.blueBg },
  FAILED: { label: "失败", color: T.red, bg: T.redBg },
  OVERLIMIT: { label: "超限", color: T.red, bg: T.redBg },
  QUALITY_ERROR: { label: "质量异常", color: T.red, bg: T.redBg },
  UPLOADED: { label: "待处理", color: T.textDim, bg: "rgba(122,114,104,0.08)" },
};

const TASKS = [
  { id:"t1", name:"斗破苍穹", words:568342, chapters:1648, tier:"standard", status:"DONE", progress:100, time:"28分12秒", tokens:"1.2M", degraded:0, flagged:0, date:"2026-04-15" },
  { id:"t2", name:"凡人修仙传", words:744891, chapters:2446, tier:"standard", status:"DONE_DEGRADED", progress:100, time:"34分08秒", tokens:"1.8M", degraded:3, flagged:5, date:"2026-04-15" },
  { id:"t3", name:"诡秘之主", words:392057, chapters:1394, tier:"standard", status:"PROCESSING_E", progress:72, time:"—", tokens:"890K", degraded:1, flagged:2, date:"2026-04-16" },
  { id:"t4", name:"大奉打更人", words:421300, chapters:987, tier:"standard", status:"PROCESSING_B", progress:18, time:"—", tokens:"210K", degraded:0, flagged:0, date:"2026-04-16" },
  { id:"t5", name:"我师兄实在太稳健了", words:38200, chapters:0, tier:"short", status:"FAILED", progress:45, time:"—", tokens:"180K", degraded:4, flagged:12, date:"2026-04-16" },
  { id:"t6", name:"夜的命名术", words:289400, chapters:892, tier:"standard", status:"QUALITY_ERROR", progress:80, time:"—", tokens:"1.1M", degraded:2, flagged:33, date:"2026-04-14" },
  { id:"t7", name:"修真聊天群", words:612000, chapters:2100, tier:"standard", status:"OVERLIMIT", progress:65, time:"—", tokens:"2.0M", degraded:1, flagged:8, date:"2026-04-13" },
  { id:"t8", name:"一念永恒", words:498000, chapters:1314, tier:"standard", status:"UPLOADED", progress:0, time:"—", tokens:"—", degraded:0, flagged:0, date:"2026-04-17" },
];

const CHAPTERS = Array.from({ length: 60 }, (_, i) => {
  const ch = i + 1;
  const isTurning = [6,12,18,24,30,36,42,48,54,60].includes(ch);
  const isFlagged = [7, 23, 41, 52, 58].includes(ch);
  const words = isTurning ? 420 + Math.floor(Math.random()*80) : 200 + Math.floor(Math.random()*200);
  return { chapter:ch, title:`第${String(ch).padStart(2,"0")}章`, subtitle:["初入江湖","拜师学艺","首次历练","暗流涌动","宗门大比","生死一战","突破瓶颈","意外之喜","阴谋初现","力挽狂澜","故人重逢","天降奇缘","险象环生","破茧成蝶","登顶之路"][i%15], words, versions:isFlagged?2:1, status:isFlagged?"flagged":"done", isTurning, flagReason:isFlagged?(ch===7?"new_character":ch===23?"word_count":"new_character"):null };
});

const PLANS = [
  { id:"p1", name:"方案A · Claude主力", b:"claude-sonnet-4", cd:"claude-sonnet-4", e:"claude-haiku", active:true },
  { id:"p2", name:"方案B · Moonshot主力", b:"moonshot-v1-128k", cd:"moonshot-v1-32k", e:"moonshot-v1-8k", active:true },
  { id:"p3", name:"方案C · Gemini主力", b:"gemini-1.5-pro", cd:"gemini-1.5-pro", e:"gemini-1.5-flash", active:false },
];

// ─── Components ───
const Chip = ({ status }) => {
  const s = STATUS[status] || STATUS.UPLOADED;
  return <span style={{ display:"inline-flex", alignItems:"center", gap:5, padding:"3px 10px", borderRadius:20, fontSize:11, fontWeight:600, color:s.color, background:s.bg, letterSpacing:0.3 }}>
    {status.startsWith("PROCESSING") && <span style={{ width:5, height:5, borderRadius:"50%", background:s.color, animation:"pulse 1.5s infinite" }} />}
    {s.label}
  </span>;
};

const Btn = ({ children, primary, danger, small, disabled, onClick, style:sx }) => (
  <button disabled={disabled} onClick={onClick} style={{
    padding:small?"6px 14px":"10px 20px", borderRadius:8, border:primary?"none":`1px solid ${T.border}`,
    background:primary?(danger?"#C53030":T.gold):"#fff", color:primary?"#fff":T.text,
    fontSize:small?12:13, fontWeight:600, cursor:disabled?"not-allowed":"pointer",
    opacity:disabled?0.4:1, transition:"all 0.2s", letterSpacing:0.3, boxShadow:primary?"0 1px 3px rgba(0,0,0,0.12)":"none", ...sx,
  }} />
);

const Input = ({ placeholder, value, onChange, type="text", style:sx }) => (
  <input type={type} placeholder={placeholder} value={value} onChange={onChange} style={{
    width:"100%", padding:"10px 14px", borderRadius:8, border:`1px solid ${T.border}`, background:T.bgInput,
    color:T.text, fontSize:13, outline:"none", boxSizing:"border-box", transition:"border 0.2s", ...sx,
  }} onFocus={e=>e.target.style.borderColor=T.borderFocus} onBlur={e=>e.target.style.borderColor=T.border} />
);

const Modal = ({ open, onClose, title, children, width=520 }) => {
  if (!open) return null;
  return <div onClick={onClose} style={{ position:"fixed", inset:0, background:"rgba(44,37,32,0.3)", backdropFilter:"blur(6px)", display:"flex", alignItems:"center", justifyContent:"center", zIndex:1000, animation:"fadeIn 0.15s" }}>
    <div onClick={e=>e.stopPropagation()} style={{ background:"#fff", borderRadius:16, width, maxWidth:"92vw", maxHeight:"88vh", overflow:"auto", boxShadow:T.shadowLg, animation:"slideUp 0.25s" }}>
      <div style={{ padding:"18px 24px", borderBottom:`1px solid ${T.border}`, display:"flex", justifyContent:"space-between", alignItems:"center" }}>
        <span style={{ fontSize:15, fontWeight:700, color:T.text }}>{title}</span>
        <span onClick={onClose} style={{ cursor:"pointer", color:T.textMuted, fontSize:18, lineHeight:1, width:28, height:28, display:"flex", alignItems:"center", justifyContent:"center", borderRadius:6, transition:"background 0.15s" }} onMouseEnter={e=>e.currentTarget.style.background=T.bgHover} onMouseLeave={e=>e.currentTarget.style.background="transparent"}>✕</span>
      </div>
      <div style={{ padding:24 }}>{children}</div>
    </div>
  </div>;
};

const Bar = ({ value, color=T.gold, h=4 }) => (
  <div style={{ width:"100%", height:h, borderRadius:h, background:T.border, overflow:"hidden" }}>
    <div style={{ width:`${value}%`, height:"100%", borderRadius:h, background:color, transition:"width 0.8s cubic-bezier(0.4,0,0.2,1)" }} />
  </div>
);

const Sidebar = ({ current, onNav }) => {
  const items = [
    { id:"dashboard", icon:"◫", label:"任务面板" },
    { id:"upload", icon:"⬆", label:"上传处理" },
    { id:"admin", icon:"⚙", label:"模型方案" },
  ];
  return <div style={{ width:216, minHeight:"100vh", background:"#fff", borderRight:`1px solid ${T.border}`, display:"flex", flexDirection:"column", flexShrink:0 }}>
    <div style={{ padding:"22px 18px 28px" }}>
      <div style={{ display:"flex", alignItems:"center", gap:10 }}>
        <div style={{ width:32, height:32, borderRadius:8, background:`linear-gradient(135deg, ${T.goldLight}, ${T.gold})`, display:"flex", alignItems:"center", justifyContent:"center", fontSize:15, color:"#fff", fontWeight:800 }}>N</div>
        <div>
          <div style={{ fontSize:14, fontWeight:700, color:T.text, letterSpacing:0.8 }}>NovelForge</div>
          <div style={{ fontSize:10, color:T.textMuted }}>框架提取系统</div>
        </div>
      </div>
    </div>
    <div style={{ padding:"0 8px", flex:1 }}>
      {items.map(it => (
        <div key={it.id} onClick={()=>onNav(it.id)} style={{
          padding:"9px 12px", borderRadius:8, marginBottom:1, cursor:"pointer", display:"flex", alignItems:"center", gap:9,
          background:current===it.id?T.goldBg:"transparent", color:current===it.id?T.gold:T.textDim,
          transition:"all 0.15s", fontSize:13, fontWeight:current===it.id?600:400,
        }}>
          <span style={{ fontSize:15, width:20, textAlign:"center", opacity:0.7 }}>{it.icon}</span>{it.label}
        </div>
      ))}
    </div>
    <div style={{ padding:"14px 18px", borderTop:`1px solid ${T.border}` }}>
      <div style={{ display:"flex", alignItems:"center", gap:9 }}>
        <div style={{ width:28, height:28, borderRadius:"50%", background:T.bgHover, display:"flex", alignItems:"center", justifyContent:"center", fontSize:11, color:T.textDim, fontWeight:600 }}>管</div>
        <div>
          <div style={{ fontSize:12, color:T.text, fontWeight:500 }}>管理员</div>
          <div style={{ fontSize:10, color:T.textMuted }}>admin@internal</div>
        </div>
      </div>
    </div>
  </div>;
};

// ─── Pages ───
const LoginPage = ({ onLogin }) => {
  const [user, setUser] = useState("");
  const [pass, setPass] = useState("");
  return <div style={{ minHeight:"100vh", background:"linear-gradient(145deg, #F7F5F2 0%, #EDE8E0 50%, #F0EBE3 100%)", display:"flex", alignItems:"center", justifyContent:"center", position:"relative", overflow:"hidden" }}>
    <div style={{ position:"absolute", inset:0, opacity:0.025, backgroundImage:"repeating-linear-gradient(0deg,transparent,transparent 80px,rgba(153,107,31,0.4) 80px,rgba(153,107,31,0.4) 81px),repeating-linear-gradient(90deg,transparent,transparent 80px,rgba(153,107,31,0.4) 80px,rgba(153,107,31,0.4) 81px)" }} />
    <div style={{ position:"absolute", top:"12%", left:"7%", fontSize:220, color:T.gold, opacity:0.025, fontWeight:900, fontFamily:"serif", lineHeight:1, userSelect:"none" }}>書</div>
    <div style={{ position:"absolute", bottom:"8%", right:"5%", fontSize:300, color:T.gold, opacity:0.018, fontWeight:900, fontFamily:"serif", lineHeight:1, userSelect:"none" }}>卷</div>
    <div style={{ width:400, position:"relative", zIndex:1, animation:"slideUp 0.5s" }}>
      <div style={{ textAlign:"center", marginBottom:36 }}>
        <div style={{ width:52, height:52, borderRadius:14, background:`linear-gradient(135deg, ${T.goldLight}, ${T.gold})`, display:"inline-flex", alignItems:"center", justifyContent:"center", fontSize:22, color:"#fff", fontWeight:800, marginBottom:14, boxShadow:"0 4px 14px rgba(153,107,31,0.2)" }}>N</div>
        <h1 style={{ fontSize:24, fontWeight:700, color:T.text, margin:"0 0 4px", letterSpacing:2 }}>NovelForge</h1>
        <p style={{ fontSize:13, color:T.textMuted, margin:0 }}>小说框架提取与结构重组系统</p>
      </div>
      <div style={{ background:"#fff", borderRadius:16, padding:32, boxShadow:T.shadowLg }}>
        <div style={{ marginBottom:16 }}>
          <label style={{ fontSize:12, color:T.textDim, marginBottom:6, display:"block", fontWeight:500 }}>用户名</label>
          <Input placeholder="请输入用户名" value={user} onChange={e=>setUser(e.target.value)} />
        </div>
        <div style={{ marginBottom:24 }}>
          <label style={{ fontSize:12, color:T.textDim, marginBottom:6, display:"block", fontWeight:500 }}>密码</label>
          <Input type="password" placeholder="请输入密码" value={pass} onChange={e=>setPass(e.target.value)} />
        </div>
        <Btn primary onClick={onLogin} style={{ width:"100%" }}>登 录</Btn>
      </div>
      <p style={{ textAlign:"center", fontSize:11, color:T.textMuted, marginTop:20 }}>内部系统 · 仅限授权人员访问</p>
    </div>
  </div>;
};

const DashboardPage = ({ onSelect }) => {
  const [filter, setFilter] = useState("all");
  const [search, setSearch] = useState("");
  const filtered = TASKS.filter(t => {
    if (filter==="processing") return t.status.startsWith("PROCESSING");
    if (filter==="done") return t.status==="DONE"||t.status==="DONE_DEGRADED";
    if (filter==="error") return ["FAILED","OVERLIMIT","QUALITY_ERROR"].includes(t.status);
    return true;
  }).filter(t => !search || t.name.includes(search));
  const stats = { total:TASKS.length, processing:TASKS.filter(t=>t.status.startsWith("PROCESSING")).length, done:TASKS.filter(t=>t.status==="DONE"||t.status==="DONE_DEGRADED").length, error:TASKS.filter(t=>["FAILED","OVERLIMIT","QUALITY_ERROR"].includes(t.status)).length };

  return <div>
    <div style={{ marginBottom:24 }}>
      <h2 style={{ fontSize:20, fontWeight:700, color:T.text, margin:"0 0 4px" }}>任务面板</h2>
      <p style={{ fontSize:13, color:T.textDim, margin:0 }}>管理小说处理任务，监控进度与质量</p>
    </div>

    <div style={{ display:"grid", gridTemplateColumns:"repeat(4,1fr)", gap:12, marginBottom:22 }}>
      {[
        { label:"全部任务", value:stats.total, color:T.text },
        { label:"处理中", value:stats.processing, color:T.blue },
        { label:"已完成", value:stats.done, color:T.green },
        { label:"异常", value:stats.error, color:T.red },
      ].map(s => (
        <div key={s.label} style={{ background:"#fff", borderRadius:12, padding:"15px 18px", boxShadow:T.shadow }}>
          <div style={{ fontSize:11, color:T.textMuted, marginBottom:5, letterSpacing:0.5, fontWeight:500 }}>{s.label}</div>
          <div style={{ fontSize:28, fontWeight:700, color:s.color, fontVariantNumeric:"tabular-nums" }}>{s.value}</div>
        </div>
      ))}
    </div>

    <div style={{ display:"flex", gap:6, marginBottom:14, flexWrap:"wrap", alignItems:"center" }}>
      {[["all","全部"],["processing","处理中"],["done","已完成"],["error","异常"]].map(([k,l]) => (
        <div key={k} onClick={()=>setFilter(k)} style={{
          padding:"5px 14px", borderRadius:20, cursor:"pointer", fontSize:12, fontWeight:500, transition:"all 0.15s",
          background:filter===k?T.goldBg:"transparent", color:filter===k?T.gold:T.textDim,
          border:`1px solid ${filter===k?T.gold+"30":"transparent"}`,
        }}>{l}</div>
      ))}
      <div style={{ flex:1 }} />
      <Input placeholder="搜索书名…" value={search} onChange={e=>setSearch(e.target.value)} style={{ width:200, padding:"7px 12px", fontSize:12 }} />
    </div>

    <div style={{ background:"#fff", borderRadius:12, overflow:"hidden", boxShadow:T.shadow }}>
      <div style={{ display:"grid", gridTemplateColumns:"2fr 1fr 1fr 110px 80px 40px", padding:"10px 18px", borderBottom:`1px solid ${T.border}`, gap:12 }}>
        {["书名","字数 / 档位","状态","进度","耗时",""].map(h => (
          <div key={h} style={{ fontSize:11, color:T.textMuted, fontWeight:600, letterSpacing:0.5 }}>{h}</div>
        ))}
      </div>
      {filtered.map((t, i) => (
        <div key={t.id} onClick={()=>onSelect(t)} style={{
          display:"grid", gridTemplateColumns:"2fr 1fr 1fr 110px 80px 40px", padding:"13px 18px", gap:12,
          borderBottom:i<filtered.length-1?`1px solid ${T.border}`:"none", cursor:"pointer",
          transition:"background 0.12s", alignItems:"center",
        }} onMouseEnter={e=>e.currentTarget.style.background=T.bgHover} onMouseLeave={e=>e.currentTarget.style.background="transparent"}>
          <div>
            <div style={{ fontSize:14, fontWeight:600, color:T.text, marginBottom:1 }}>{t.name}</div>
            <div style={{ fontSize:11, color:T.textMuted }}>{t.date}</div>
          </div>
          <div>
            <div style={{ fontSize:13, color:T.text }}>{(t.words/10000).toFixed(1)}万字</div>
            <div style={{ fontSize:11, color:T.textMuted }}>{t.tier==="short"?"短篇":"标准篇"} · {t.chapters||"无章节"}章</div>
          </div>
          <Chip status={t.status} />
          <div style={{ display:"flex", alignItems:"center", gap:6 }}>
            <Bar value={t.progress} color={STATUS[t.status]?.color||T.textDim} h={3} />
            <span style={{ fontSize:11, color:T.textDim, fontVariantNumeric:"tabular-nums", minWidth:30, textAlign:"right" }}>{t.progress}%</span>
          </div>
          <div style={{ fontSize:12, color:T.textDim, fontVariantNumeric:"tabular-nums" }}>{t.time}</div>
          <div style={{ fontSize:14, color:T.textMuted, textAlign:"right" }}>›</div>
        </div>
      ))}
      {filtered.length===0 && <div style={{ padding:40, textAlign:"center", color:T.textMuted, fontSize:13 }}>暂无匹配任务</div>}
    </div>
  </div>;
};

const UploadPage = () => {
  const [files, setFiles] = useState([
    { name:"一世之尊.txt", size:"3.2MB", words:"45.8万字" },
    { name:"牧神记.txt", size:"4.1MB", words:"62.3万字" },
  ]);
  const [plan, setPlan] = useState("p1");
  const [showConfirm, setShowConfirm] = useState(false);
  const [dragging, setDragging] = useState(false);

  return <div>
    <div style={{ marginBottom:24 }}>
      <h2 style={{ fontSize:20, fontWeight:700, color:T.text, margin:"0 0 4px" }}>上传处理</h2>
      <p style={{ fontSize:13, color:T.textDim, margin:0 }}>拖拽 TXT 文件到此处，选择模型方案后启动</p>
    </div>

    <div onClick={()=>setFiles(f=>[...f,{name:"圣墟.txt",size:"4.8MB",words:"78.1万字"}])}
      onDragOver={e=>{e.preventDefault();setDragging(true)}} onDragLeave={()=>setDragging(false)} onDrop={e=>{e.preventDefault();setDragging(false)}}
      style={{ border:`2px dashed ${dragging?T.goldLight:T.border}`, borderRadius:14, padding:"44px 20px", textAlign:"center", background:dragging?T.goldBg:"#fff", transition:"all 0.25s", cursor:"pointer", marginBottom:20 }}>
      <div style={{ fontSize:36, marginBottom:10, opacity:0.35 }}>📄</div>
      <div style={{ fontSize:14, color:T.text, marginBottom:4, fontWeight:500 }}>拖拽 TXT 文件到此处，或点击选择</div>
      <div style={{ fontSize:12, color:T.textMuted }}>支持批量上传 · 单文件 ≤ 5MB · 5,000–1,000,000 字</div>
    </div>

    {files.length>0 && <div style={{ background:"#fff", borderRadius:12, marginBottom:20, overflow:"hidden", boxShadow:T.shadow }}>
      <div style={{ padding:"10px 18px", borderBottom:`1px solid ${T.border}`, fontSize:12, color:T.textDim, fontWeight:600 }}>已选文件 ({files.length})</div>
      {files.map((f,i) => (
        <div key={i} style={{ display:"flex", alignItems:"center", padding:"11px 18px", borderBottom:i<files.length-1?`1px solid ${T.border}`:"none", gap:12 }}>
          <span style={{ fontSize:18, opacity:0.4 }}>📄</span>
          <div style={{ flex:1 }}>
            <div style={{ fontSize:13, color:T.text, fontWeight:500 }}>{f.name}</div>
            <div style={{ fontSize:11, color:T.textMuted }}>{f.size} · {f.words}</div>
          </div>
          <span style={{ fontSize:11, color:T.green, background:T.greenBg, padding:"2px 10px", borderRadius:10, fontWeight:500 }}>就绪</span>
          <span onClick={()=>setFiles(files.filter((_,j)=>j!==i))} style={{ cursor:"pointer", color:T.textMuted, fontSize:15, padding:"0 4px", borderRadius:4 }}>✕</span>
        </div>
      ))}
    </div>}

    <div style={{ background:"#fff", borderRadius:12, padding:18, marginBottom:20, boxShadow:T.shadow }}>
      <div style={{ fontSize:13, fontWeight:600, color:T.text, marginBottom:12 }}>选择模型方案</div>
      <div style={{ display:"grid", gridTemplateColumns:"repeat(auto-fill, minmax(240px, 1fr))", gap:10 }}>
        {PLANS.filter(p=>p.active).map(p => (
          <div key={p.id} onClick={()=>setPlan(p.id)} style={{
            padding:14, borderRadius:10, cursor:"pointer", transition:"all 0.15s",
            border:`1.5px solid ${plan===p.id?T.goldLight:T.border}`, background:plan===p.id?T.goldBg:"transparent",
          }}>
            <div style={{ display:"flex", alignItems:"center", gap:8, marginBottom:8 }}>
              <div style={{ width:16, height:16, borderRadius:"50%", border:`2px solid ${plan===p.id?T.gold:T.border}`, display:"flex", alignItems:"center", justifyContent:"center" }}>
                {plan===p.id && <div style={{ width:8, height:8, borderRadius:"50%", background:T.gold }} />}
              </div>
              <span style={{ fontSize:13, fontWeight:600, color:plan===p.id?T.gold:T.text }}>{p.name}</span>
            </div>
            <div style={{ fontSize:11, color:T.textDim, paddingLeft:24, lineHeight:1.6 }}>B: {p.b}<br/>C/D: {p.cd}<br/>E: {p.e}</div>
          </div>
        ))}
      </div>
    </div>
    <div style={{ display:"flex", gap:10 }}>
      <Btn primary onClick={()=>setShowConfirm(true)} disabled={files.length===0}>启动处理 ({files.length} 本)</Btn>
      <Btn onClick={()=>setFiles([])}>清空列表</Btn>
    </div>

    <Modal open={showConfirm} onClose={()=>setShowConfirm(false)} title="确认启动处理">
      <div style={{ fontSize:13, color:T.text, lineHeight:1.8, marginBottom:20 }}>
        即将处理 <strong style={{ color:T.gold }}>{files.length}</strong> 本小说，使用 <strong style={{ color:T.gold }}>{PLANS.find(p=>p.id===plan)?.name}</strong>。
        <br/>启动后模型方案将冻结，处理过程中不可切换。
      </div>
      <div style={{ display:"flex", gap:10, justifyContent:"flex-end" }}>
        <Btn onClick={()=>setShowConfirm(false)}>取消</Btn>
        <Btn primary onClick={()=>setShowConfirm(false)}>确认启动</Btn>
      </div>
    </Modal>
  </div>;
};

const TaskDetailPage = ({ task, onBack }) => {
  const [tab, setTab] = useState("chapters");
  const [selectedCh, setSelectedCh] = useState(null);
  const [showRegenModal, setShowRegenModal] = useState(false);
  const [showVersionModal, setShowVersionModal] = useState(false);

  const pipeline = [
    { key:"B", label:"层级摘要", done:!["UPLOADED"].includes(task.status) },
    { key:"C", label:"骨架重构", done:!["UPLOADED","PROCESSING_B"].includes(task.status) },
    { key:"D", label:"Beat Sheet", done:!["UPLOADED","PROCESSING_B","PROCESSING_C"].includes(task.status) },
    { key:"E", label:"逐章扩写", done:!["UPLOADED","PROCESSING_B","PROCESSING_C","PROCESSING_D"].includes(task.status) },
    { key:"F", label:"封装输出", done:task.status==="DONE"||task.status==="DONE_DEGRADED" },
  ];
  const canDownload = task.status==="DONE"||task.status==="DONE_DEGRADED";
  const canRestart = ["FAILED","OVERLIMIT","QUALITY_ERROR"].includes(task.status);

  return <div>
    <div style={{ display:"flex", alignItems:"center", gap:10, marginBottom:22 }}>
      <span onClick={onBack} style={{ cursor:"pointer", color:T.textMuted, fontSize:18, padding:"4px 8px", borderRadius:6, transition:"all 0.15s" }} onMouseEnter={e=>{e.target.style.color=T.gold;e.target.style.background=T.goldBg}} onMouseLeave={e=>{e.target.style.color=T.textMuted;e.target.style.background="transparent"}}>←</span>
      <div style={{ flex:1 }}>
        <div style={{ display:"flex", alignItems:"center", gap:10 }}>
          <h2 style={{ fontSize:20, fontWeight:700, color:T.text, margin:0 }}>{task.name}</h2>
          <Chip status={task.status} />
        </div>
        <div style={{ fontSize:12, color:T.textMuted, marginTop:3 }}>{(task.words/10000).toFixed(1)}万字 · {task.chapters||"无章节标识"}章 · {task.tier==="short"?"短篇":"标准篇"} · Token: {task.tokens}</div>
      </div>
      <div style={{ display:"flex", gap:8 }}>
        {canRestart && <Btn small danger primary>手动重启</Btn>}
        {canDownload && <Btn small primary>下载纲要</Btn>}
      </div>
    </div>

    <div style={{ background:"#fff", borderRadius:12, padding:20, marginBottom:16, boxShadow:T.shadow }}>
      <div style={{ fontSize:11, fontWeight:600, color:T.textMuted, marginBottom:14, letterSpacing:0.5 }}>处理流程</div>
      <div style={{ display:"flex", alignItems:"center" }}>
        {pipeline.map((p, i) => {
          const isCurrent = task.status===`PROCESSING_${p.key}`;
          return <div key={p.key} style={{ flex:1, display:"flex", alignItems:"center" }}>
            <div style={{ display:"flex", flexDirection:"column", alignItems:"center", flex:1 }}>
              <div style={{
                width:32, height:32, borderRadius:"50%", display:"flex", alignItems:"center", justifyContent:"center",
                fontSize:12, fontWeight:700, transition:"all 0.3s",
                background:p.done?T.gold:isCurrent?"#fff":"#fff",
                color:p.done?"#fff":isCurrent?T.gold:T.textMuted,
                border:`2px solid ${p.done?T.gold:isCurrent?T.gold:T.border}`,
                boxShadow:isCurrent?`0 0 0 4px ${T.goldBg}`:"none",
              }}>
                {p.done?"✓":p.key}
              </div>
              <div style={{ fontSize:11, color:p.done?T.text:isCurrent?T.gold:T.textMuted, marginTop:6, fontWeight:isCurrent?600:400 }}>{p.label}</div>
            </div>
            {i<pipeline.length-1 && <div style={{ height:2, flex:"0 0 40px", background:p.done?T.gold:T.border, borderRadius:1, margin:"0 -4px", marginBottom:20, transition:"background 0.3s" }} />}
          </div>;
        })}
      </div>
    </div>

    <div style={{ display:"grid", gridTemplateColumns:"repeat(4,1fr)", gap:10, marginBottom:16 }}>
      {[
        { label:"处理耗时", value:task.time },
        { label:"降级卡", value:task.degraded, warn:task.degraded>0 },
        { label:"Flagged 章节", value:task.flagged, warn:task.flagged>0 },
        { label:"总进度", value:`${task.progress}%` },
      ].map(s => (
        <div key={s.label} style={{ background:"#fff", borderRadius:10, padding:"11px 16px", boxShadow:T.shadow }}>
          <div style={{ fontSize:11, color:T.textMuted, marginBottom:3 }}>{s.label}</div>
          <div style={{ fontSize:20, fontWeight:700, color:s.warn?T.amber:T.text }}>{s.value}</div>
        </div>
      ))}
    </div>

    <div style={{ display:"flex", gap:0, marginBottom:14, borderBottom:`1px solid ${T.border}` }}>
      {[["chapters","章节概览"],["analysis","骨架分析"],["logs","处理日志"]].map(([k,l]) => (
        <div key={k} onClick={()=>setTab(k)} style={{
          padding:"9px 16px", cursor:"pointer", fontSize:13, fontWeight:500, transition:"all 0.15s",
          color:tab===k?T.gold:T.textDim, borderBottom:`2px solid ${tab===k?T.gold:"transparent"}`, marginBottom:-1,
        }}>{l}</div>
      ))}
    </div>

    {tab==="chapters" && <div>
      <div style={{ display:"grid", gridTemplateColumns:"repeat(10,1fr)", gap:5, marginBottom:16 }}>
        {CHAPTERS.map(ch => (
          <div key={ch.chapter} onClick={()=>{setSelectedCh(ch);if(ch.status==="flagged")setShowVersionModal(true)}} style={{
            padding:"7px 3px", borderRadius:8, textAlign:"center", cursor:"pointer", transition:"all 0.15s",
            border:`1px solid ${ch.status==="flagged"?T.amber+"50":ch.isTurning?T.gold+"35":T.border}`,
            background:ch.status==="flagged"?T.amberBg:ch.isTurning?T.goldBg:"#fff",
            boxShadow:ch.status==="flagged"||ch.isTurning?"none":T.shadow,
          }} onMouseEnter={e=>e.currentTarget.style.transform="translateY(-1px)"} onMouseLeave={e=>e.currentTarget.style.transform="translateY(0)"}>
            <div style={{ fontSize:11, fontWeight:700, color:ch.status==="flagged"?T.amber:ch.isTurning?T.gold:T.text }}>{ch.chapter}</div>
            <div style={{ fontSize:8, color:T.textMuted, marginTop:1, overflow:"hidden", textOverflow:"ellipsis", whiteSpace:"nowrap" }}>{ch.subtitle}</div>
            <div style={{ fontSize:9, color:ch.status==="flagged"?T.amber:T.textMuted, marginTop:1 }}>{ch.words}字</div>
            {ch.versions>1 && <div style={{ fontSize:8, color:T.purple, marginTop:1, fontWeight:600 }}>v{ch.versions}</div>}
          </div>
        ))}
      </div>
      <div style={{ display:"flex", gap:16, fontSize:11, color:T.textMuted }}>
        <span><span style={{ display:"inline-block", width:8, height:8, borderRadius:2, background:T.goldBg, border:`1px solid ${T.gold}35`, marginRight:4, verticalAlign:"middle" }} />关键转折章</span>
        <span><span style={{ display:"inline-block", width:8, height:8, borderRadius:2, background:T.amberBg, border:`1px solid ${T.amber}40`, marginRight:4, verticalAlign:"middle" }} />Flagged</span>
        <span><span style={{ display:"inline-block", width:8, height:8, borderRadius:2, background:"#fff", border:`1px solid ${T.border}`, marginRight:4, verticalAlign:"middle" }} />正常</span>
      </div>
    </div>}

    {tab==="analysis" && <div style={{ background:"#fff", borderRadius:12, overflow:"hidden", boxShadow:T.shadow }}>
      {[
        ["风格特征分析","本作以第三人称限制视角为主，语言风格干练有力，节奏把控精准。在描写战斗场景时，多用短句叠加以营造紧迫感；在描写日常场景时则较为从容，善用白描手法勾勒人物性格。整体叙事节奏遵循典型的升级文模式：挑战—突破—收获—新挑战，章节衔接自然流畅。"],
        ["故事框架","萧炎因家族天才陨落而踏上修炼之路，拜药老为师习得炼药术，在斗气大陆各势力间纵横成长，最终突破斗帝成为大陆最强者。故事以单一主线驱动，辅以感情线与宗门争斗两条副线。"],
        ["人物网络","主角：萧炎（废材逆袭型主角）\n核心关系：药老（师徒）、萧薰儿（青梅竹马）、美杜莎（由敌转友）\n主要反派：魂殿殿主（终极BOSS）、云山（中期对手）"],
        ["世界观要点","斗气大陆：斗之气修炼体系，境界从斗者到斗帝共九大阶段。\n异火体系：共23种天地异火，可用于炼药与战斗增幅。\n势力格局：宗门、家族、帝国三足鼎立。"],
        ["主线梳理","主线一：修炼成长（废材→斗帝）\n主线二：复仇之路（纳兰嫣然退婚→三年之约）\n主线三：对抗魂殿（拯救药老→最终决战）"],
        ["阶段划分","第一阶段（1–10章）：废材觉醒与拜师\n第二阶段（11–22章）：宗门磨炼与首次出山\n第三阶段（23–35章）：大陆游历与异火收集\n第四阶段（36–48章）：各方势力交锋\n第五阶段（49–60章）：最终决战与登顶"],
      ].map(([title,content],i) => (
        <div key={title} style={{ padding:"14px 20px", borderBottom:i<5?`1px solid ${T.border}`:"none" }}>
          <div style={{ fontSize:13, fontWeight:600, color:T.gold, marginBottom:6 }}>{title}</div>
          <div style={{ fontSize:13, color:T.text, lineHeight:1.8, whiteSpace:"pre-line" }}>{content}</div>
        </div>
      ))}
    </div>}

    {tab==="logs" && <div style={{ background:"#fff", borderRadius:12, overflow:"hidden", boxShadow:T.shadow }}>
      {[
        { time:"16:42:08", stage:"B", msg:"切片完成 — 共 52 个摘要单元", ok:true },
        { time:"16:42:10", stage:"B", msg:"开始并发处理摘要（10 并发）", ok:true },
        { time:"16:48:32", stage:"B", msg:"摘要完成 — 49 标准卡 + 3 降级卡", ok:true },
        { time:"16:48:33", stage:"C", msg:"骨架重构开始", ok:true },
        { time:"16:50:12", stage:"C", msg:"全局常数 + 骨架分析生成完成", ok:true },
        { time:"16:50:13", stage:"D", msg:"Beat Sheet 生成开始 — M=52, 情况一", ok:true },
        { time:"16:53:45", stage:"D", msg:"60 章 Beat Sheet 全部生成，2 章 consistency_flag", ok:true },
        { time:"16:53:46", stage:"E", msg:"第一组扩写开始（01–30 章）", ok:true },
        { time:"17:02:18", stage:"E", msg:"第一组完成 — flagged: 2 章 (new_character)", ok:false },
        { time:"17:02:19", stage:"E", msg:"第二组扩写开始（31–60 章）", ok:true },
      ].map((log,i) => (
        <div key={i} style={{ display:"flex", alignItems:"flex-start", gap:12, padding:"9px 18px", borderBottom:`1px solid ${T.border}`, fontSize:12 }}>
          <span style={{ color:T.textMuted, fontFamily:"monospace", fontSize:11, minWidth:58 }}>{log.time}</span>
          <span style={{ color:T.blue, fontWeight:600, minWidth:16 }}>{log.stage}</span>
          <span style={{ color:log.ok?T.text:T.amber, flex:1 }}>{log.msg}</span>
        </div>
      ))}
    </div>}

    <Modal open={showVersionModal} onClose={()=>setShowVersionModal(false)} title={`${selectedCh?.title} ${selectedCh?.subtitle} — 版本对比`} width={780}>
      {selectedCh && <div>
        <div style={{ display:"flex", gap:4, marginBottom:14 }}>
          <span style={{ fontSize:11, padding:"3px 10px", borderRadius:10, background:T.amberBg, color:T.amber, fontWeight:500 }}>flagged: {selectedCh.flagReason}</span>
          {selectedCh.isTurning && <span style={{ fontSize:11, padding:"3px 10px", borderRadius:10, background:T.goldBg, color:T.gold, fontWeight:500 }}>关键转折章</span>}
        </div>
        <div style={{ display:"grid", gridTemplateColumns:"1fr 1fr", gap:14 }}>
          <div style={{ background:T.bg, border:`1px solid ${T.border}`, borderRadius:10, overflow:"hidden" }}>
            <div style={{ padding:"10px 14px", borderBottom:`1px solid ${T.border}`, display:"flex", justifyContent:"space-between", alignItems:"center" }}>
              <div><span style={{ fontSize:12, fontWeight:600, color:T.text }}>版本 1</span><span style={{ fontSize:11, color:T.green, marginLeft:8, fontWeight:500 }}>当前激活</span></div>
              <span style={{ fontSize:11, color:T.textMuted }}>{selectedCh.words}字</span>
            </div>
            <div style={{ padding:14, fontSize:12.5, color:T.text, lineHeight:1.85, maxHeight:250, overflow:"auto" }}>萧炎站在悬崖边，目光凝视着远方的云海翻涌。三年之约的期限将近，他必须在这最后的时间里完成突破。药老的声音在脑海中回响："小家伙，你的潜力远不止于此。"他深吸一口气，斗气在经脉中奔涌，一股全新的力量正在觉醒……</div>
          </div>
          <div style={{ background:T.bg, border:`1.5px solid ${T.gold}25`, borderRadius:10, overflow:"hidden" }}>
            <div style={{ padding:"10px 14px", borderBottom:`1px solid ${T.border}`, display:"flex", justifyContent:"space-between", alignItems:"center" }}>
              <div><span style={{ fontSize:12, fontWeight:600, color:T.text }}>版本 2</span><span style={{ fontSize:11, color:T.amber, marginLeft:8, fontWeight:500 }}>待采用</span></div>
              <span style={{ fontSize:11, color:T.textMuted }}>{selectedCh.words+35}字</span>
            </div>
            <div style={{ padding:14, fontSize:12.5, color:T.text, lineHeight:1.85, maxHeight:250, overflow:"auto" }}>萧炎矗立于云岚宗后山的断崖之上，俯瞰着脚下如棉絮般翻滚的云海。三年之约的最后期限已不足七日，体内斗气如潮水般在经脉中回旋激荡。药老的提醒犹在耳畔——突破斗师的关键，在于将体内异火与斗气彻底融合。他缓缓闭目，异火在丹田中跳动，一股灼热而澎湃的力量正从身体深处觉醒，向着四肢百骸蔓延……</div>
          </div>
        </div>
        <div style={{ display:"flex", gap:10, justifyContent:"flex-end", marginTop:18 }}>
          <Btn small onClick={()=>setShowRegenModal(true)}>重新生成</Btn>
          <Btn small onClick={()=>setShowVersionModal(false)}>保留当前</Btn>
          <Btn small primary onClick={()=>setShowVersionModal(false)}>采用版本 2</Btn>
        </div>
      </div>}
    </Modal>

    <Modal open={showRegenModal} onClose={()=>setShowRegenModal(false)} title="确认重新生成">
      <div style={{ fontSize:13, color:T.text, lineHeight:1.8, marginBottom:20 }}>
        将为 <strong style={{ color:T.gold }}>{selectedCh?.title} {selectedCh?.subtitle}</strong> 重新生成梗概。生成后需手动采用才会替换当前版本。
      </div>
      <div style={{ display:"flex", gap:10, justifyContent:"flex-end" }}>
        <Btn onClick={()=>setShowRegenModal(false)}>取消</Btn>
        <Btn primary onClick={()=>{setShowRegenModal(false);setShowVersionModal(false)}}>确认生成</Btn>
      </div>
    </Modal>
  </div>;
};

const AdminPage = () => {
  const [showAdd, setShowAdd] = useState(false);
  return <div>
    <div style={{ display:"flex", justifyContent:"space-between", alignItems:"center", marginBottom:22 }}>
      <div>
        <h2 style={{ fontSize:20, fontWeight:700, color:T.text, margin:"0 0 4px" }}>模型方案管理</h2>
        <p style={{ fontSize:13, color:T.textDim, margin:0 }}>创建与管理各阶段模型配置方案</p>
      </div>
      <Btn primary small onClick={()=>setShowAdd(true)}>+ 新建方案</Btn>
    </div>
    <div style={{ display:"grid", gap:10 }}>
      {PLANS.map(p => (
        <div key={p.id} style={{ background:"#fff", borderRadius:12, padding:18, display:"flex", alignItems:"center", gap:16, boxShadow:T.shadow }}>
          <div style={{ flex:1 }}>
            <div style={{ display:"flex", alignItems:"center", gap:8, marginBottom:10 }}>
              <span style={{ fontSize:14, fontWeight:600, color:T.text }}>{p.name}</span>
              <span style={{ fontSize:11, padding:"2px 8px", borderRadius:10, background:p.active?T.greenBg:T.redBg, color:p.active?T.green:T.red, fontWeight:500 }}>{p.active?"启用":"停用"}</span>
            </div>
            <div style={{ display:"grid", gridTemplateColumns:"repeat(3,1fr)", gap:12 }}>
              {[["阶段 B",p.b],["阶段 C/D",p.cd],["阶段 E",p.e]].map(([label,model]) => (
                <div key={label}>
                  <div style={{ fontSize:10, color:T.textMuted, marginBottom:2, letterSpacing:0.5, fontWeight:500 }}>{label}</div>
                  <div style={{ fontSize:12, color:T.text, fontFamily:"monospace" }}>{model}</div>
                </div>
              ))}
            </div>
          </div>
          <div style={{ display:"flex", gap:6 }}>
            <Btn small>编辑</Btn>
            <Btn small>{p.active?"停用":"启用"}</Btn>
          </div>
        </div>
      ))}
    </div>

    <Modal open={showAdd} onClose={()=>setShowAdd(false)} title="新建模型方案" width={540}>
      <div style={{ display:"flex", flexDirection:"column", gap:14 }}>
        <div>
          <label style={{ fontSize:12, color:T.textDim, marginBottom:5, display:"block", fontWeight:500 }}>方案名称</label>
          <Input placeholder="如：方案D · DeepSeek主力" />
        </div>
        {[["阶段 B 主模型","长上下文理解优先"],["阶段 B 兜底模型",""],["阶段 C/D 主模型","结构归纳与规划优先"],["阶段 C/D 兜底模型",""],["阶段 E 主模型","输出稳定性优先"],["阶段 E 兜底模型",""]].map(([label,hint]) => (
          <div key={label}>
            <label style={{ fontSize:12, color:T.textDim, marginBottom:4, display:"flex", alignItems:"center", gap:6, fontWeight:500 }}>
              {label}{hint && <span style={{ fontSize:10, color:T.textMuted, fontWeight:400 }}>— {hint}</span>}
            </label>
            <Input placeholder="模型标识，如 claude-sonnet-4" />
          </div>
        ))}
        <div style={{ display:"flex", gap:10, justifyContent:"flex-end", marginTop:6 }}>
          <Btn onClick={()=>setShowAdd(false)}>取消</Btn>
          <Btn primary onClick={()=>setShowAdd(false)}>创建方案</Btn>
        </div>
      </div>
    </Modal>
  </div>;
};

// ─── App ───
export default function App() {
  const [screen, setScreen] = useState("login");
  const [page, setPage] = useState("dashboard");
  const [selectedTask, setSelectedTask] = useState(null);

  const globalCSS = `
    *{margin:0;padding:0;box-sizing:border-box}
    body{font-family:-apple-system,"PingFang SC","Noto Sans SC","Helvetica Neue",sans-serif;-webkit-font-smoothing:antialiased}
    @keyframes fadeIn{from{opacity:0}to{opacity:1}}
    @keyframes slideUp{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:translateY(0)}}
    @keyframes pulse{0%,100%{opacity:1}50%{opacity:0.35}}
    ::-webkit-scrollbar{width:5px;height:5px}
    ::-webkit-scrollbar-track{background:transparent}
    ::-webkit-scrollbar-thumb{background:${T.border};border-radius:3px}
    ::-webkit-scrollbar-thumb:hover{background:${T.textMuted}}
    ::selection{background:${T.goldBg};color:${T.gold}}
  `;

  if (screen==="login") return <>
    <style>{globalCSS}</style>
    <LoginPage onLogin={()=>setScreen("app")} />
  </>;

  return <>
    <style>{globalCSS}</style>
    <div style={{ display:"flex", minHeight:"100vh", background:T.bg }}>
      <Sidebar current={page} onNav={p=>{setPage(p);setSelectedTask(null)}} />
      <div style={{ flex:1, padding:"26px 30px", overflow:"auto", maxHeight:"100vh" }}>
        <div style={{ maxWidth:1100, margin:"0 auto", animation:"fadeIn 0.25s" }}>
          {page==="dashboard"&&!selectedTask && <DashboardPage onSelect={t=>setSelectedTask(t)} />}
          {page==="dashboard"&&selectedTask && <TaskDetailPage task={selectedTask} onBack={()=>setSelectedTask(null)} />}
          {page==="upload" && <UploadPage />}
          {page==="admin" && <AdminPage />}
        </div>
      </div>
    </div>
  </>;
}
