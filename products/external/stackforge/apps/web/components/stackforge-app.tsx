'use client'

import { FormEvent, useEffect, useState } from 'react'
import {
  Activity, ArrowRight, Bell, Boxes, Braces, CheckCircle2, ChevronDown, CircleDot,
  CloudCog, Code2, Database, GitBranch, Grid2X2, HardDrive, HelpCircle, Home,
  Layers3, LayoutDashboard, Menu, MessageSquareText, Network, Plus, Rocket,
  Search, Settings, ShieldCheck, Sparkles, TableProperties, TestTube2, Workflow, X, Zap,
} from 'lucide-react'
import type { AgentResponse, DashboardData, Mode } from '@/lib/types'

const navigation = [
  [Home, 'Overview'], [Network, 'Architecture'], [Grid2X2, 'Workspaces'], [Workflow, 'Pipelines'],
  [Database, 'Data sources'], [HardDrive, 'Data sinks'], [Rocket, 'Deployments'], [GitBranch, 'Repository'],
  [ShieldCheck, 'Governance'], [TestTube2, 'Data quality'], [Activity, 'Observability'], [Layers3, 'Environments'], [TableProperties, 'Data catalog'],
] as const

const agents = [
  [Network, 'Architect', 'Design the right platform blueprint'], [Grid2X2, 'Workspace', 'Set up an isolated project space'],
  [Workflow, 'Pipeline', 'Build a reliable ETL or ELT flow'], [Database, 'Source & sink', 'Connect systems and storage'],
  [Rocket, 'Deployment', 'Ship safely across environments'], [LayoutDashboard, 'Insights', 'Turn trusted data into decisions'],
] as const

export function StackforgeApp({ initialData }: { initialData: DashboardData }) {
  const [data, setData] = useState(initialData)
  const [mode, setMode] = useState<Mode>('ai-native')
  const [active, setActive] = useState('Overview')
  const [menuOpen, setMenuOpen] = useState(false)
  const [prompt, setPrompt] = useState('')
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState<AgentResponse | null>(null)
  const [notice, setNotice] = useState('')

  useEffect(() => {
    fetch('/api/dashboard').then(response => response.ok ? response.json() : Promise.reject()).then(setData).catch(() => setNotice('Demo data active · start FastAPI for live data'))
  }, [])

  const changeMode = async (nextMode: Mode) => {
    setMode(nextMode)
    fetch('/api/mode', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ mode: nextMode }) }).catch(() => undefined)
  }

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (prompt.trim().length < 3) return
    setLoading(true); setResult(null)
    try {
      const response = await fetch('/api/agent', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ prompt, mode }) })
      if (!response.ok) throw new Error()
      setResult(await response.json())
    } catch { setNotice('Could not reach Stackforger. Make sure the FastAPI service is running.') }
    finally { setLoading(false) }
  }

  const runSuggestion = (value: string) => { setPrompt(value); setResult(null) }

  return <div className="shell">
    <aside className={menuOpen ? 'sidebar open' : 'sidebar'}>
      <div className="mobile-brand"><Brand/><button onClick={() => setMenuOpen(false)}><X size={19}/></button></div>
      <button className="org"><span>N</span><div><b>{data.organization}</b><small>ENTERPRISE</small></div><ChevronDown size={15}/></button>
      <p className="nav-label">PLATFORM</p>
      <nav>{navigation.map(([Icon, label], index) => <div key={label}>{index === 4 && <p className="nav-label section-label">BUILD & OPERATE</p>}<button className={active === label ? 'active' : ''} onClick={() => { setActive(label); setMenuOpen(false) }}><Icon size={17}/><span>{label}</span>{active === label && <i/>}</button></div>)}</nav>
      <div className="side-foot"><button className="agent-link" onClick={() => setActive('Overview')}><Sparkles size={17}/>Stackforger AI<span/></button><button><HelpCircle size={17}/>Help & documentation</button><button><Settings size={17}/>Settings</button></div>
    </aside>
    {menuOpen && <button aria-label="Close menu" className="scrim" onClick={() => setMenuOpen(false)}/>} 
    <div className="body">
      <header><button className="menu" onClick={() => setMenuOpen(true)}><Menu size={20}/></button><Brand/><div className="crumb"><span>NovaCore</span><b>/</b><strong>{active}</strong></div><div className="header-actions"><label className="search"><Search size={16}/><input placeholder="Search systems..."/><kbd>⌘ K</kbd></label><div className="mode"><button className={mode === 'ai-native' ? 'selected' : ''} onClick={() => changeMode('ai-native')}><Sparkles size={13}/>AI native</button><button className={mode === 'dual' ? 'selected' : ''} onClick={() => changeMode('dual')}><Code2 size={13}/>Dual</button></div><button className="icon-button"><Bell size={18}/><i/></button><button className="avatar">MC</button></div></header>
      <main>
        <section className="headline"><div><span className="status"><CircleDot size={12}/>{data.system_status}</span><h1>{active === 'Overview' ? <>Good morning, <em>{data.user_name}.</em></> : active}</h1><p>{active === 'Overview' ? 'Your data platform is healthy. What would you like to forge today?' : `Manage ${active.toLowerCase()} with manual controls and specialized AI agents.`}</p></div><button className="outline" onClick={() => setNotice('Workspace creation is ready')}><Plus size={16}/>New workspace</button></section>

        <section className="forge">
          <div className="mesh"/><div className="orb"><Sparkles size={24}/></div><div className="forge-copy"><span>ORCHESTRATOR AGENT · ONLINE</span><h2>Build with intent.<br/><em>Let agents handle the rest.</em></h2><p>Describe an outcome and Stackforger will plan, configure, and deploy your data platform.</p></div>
          <form onSubmit={submit}><Sparkles size={20}/><input value={prompt} onChange={event => setPrompt(event.target.value)} placeholder="Describe what you want to build..."/><button disabled={loading}>{loading ? <span className="spinner"/> : <ArrowRight size={18}/>}</button></form>
          <div className="suggestions"><span>TRY ASKING</span>{['Build a customer 360 pipeline', 'Connect our Postgres warehouse', 'Audit production data quality'].map(item => <button key={item} onClick={() => runSuggestion(item)}>{item}<ArrowRight size={12}/></button>)}</div>
        </section>

        {result && <section className="plan"><div className="plan-head"><div><Sparkles size={18}/></div><div><span>{result.agent}</span><h3>{result.title}</h3><p>{result.summary}</p></div><b className={result.status}>{result.status === 'requires_approval' ? 'APPROVAL REQUIRED' : 'PLANNING'}</b><button onClick={() => setResult(null)}><X size={16}/></button></div><ol>{result.steps.map((step, index) => <li key={step}><span>{index + 1}</span>{step}</li>)}</ol><div className="plan-actions"><button className="primary">Approve plan <ArrowRight size={14}/></button><button>Modify request</button></div></section>}

        <section className="metrics">{data.metrics.map((metric, index) => { const icons = [Workflow, Database, Activity, Sparkles]; const Icon = icons[index]; return <article key={metric.label}><div className={`metric-icon ${metric.tone}`}><Icon size={18}/></div><span>{metric.label}</span><strong>{metric.value}</strong><small className={metric.tone}>{metric.detail}</small></article>})}</section>

        <div className="content-grid"><section className="agents panel"><PanelTitle kicker="AGENT TOOLBOX" title="Start with a specialist"/><div className="agent-grid">{agents.map(([Icon, title, copy], index) => <button key={title} onClick={() => runSuggestion(`${title} agent, help me with ${active.toLowerCase()}`)}><div className={`agent-icon color-${index}`}><Icon size={19}/></div><div><b>{title}</b><span>{copy}</span></div><ArrowRight size={15}/></button>)}</div></section>
          <section className="activity panel"><PanelTitle kicker="LIVE ACTIVITY" title="Agents at work" action="LIVE"/><div>{data.activities.map(item => <article key={item.id}><div className={`activity-icon ${item.status}`}>{item.status === 'success' ? <CheckCircle2 size={15}/> : item.status === 'running' ? <CloudCog size={15}/> : <Zap size={15}/>}</div><div><b>{item.title}</b><span>{item.agent} · {item.created_at}</span></div><em>{item.environment}</em></article>)}</div><button className="text-button">View all activity <ArrowRight size={13}/></button></section>
        </div>

        <section className="workspace-panel panel"><PanelTitle kicker="WORKSPACE REGISTRY" title="Connected environments" action={`${data.workspaces.length} ACTIVE`}/><div className="workspace-table"><div className="table-header"><span>WORKSPACE</span><span>STATUS</span><span>UTILIZATION</span><span>REGION</span></div>{data.workspaces.map(workspace => <article key={workspace.id}><div><span className="cube"><Boxes size={16}/></span><b>{workspace.name}</b></div><em className={workspace.status}><i/>{workspace.status}</em><div className="usage"><span><i style={{ width: `${workspace.utilization}%` }}/></span><b>{workspace.utilization}%</b></div><code>{workspace.region}</code></article>)}</div></section>

        {mode === 'dual' && <section className="dual-console"><div><Code2 size={19}/><div><b>Dual mode controls</b><span>Use the visual pipeline builder or switch to configuration code.</span></div></div><button onClick={() => setNotice('Visual pipeline editor opened')}>Open visual builder <ArrowRight size={14}/></button></section>}
      </main>
    </div>
    {notice && <div className="notice"><Sparkles size={16}/><span>{notice}</span><button onClick={() => setNotice('')}><X size={14}/></button></div>}
    <button className="floating" onClick={() => { setActive('Overview'); document.querySelector<HTMLInputElement>('.forge input')?.focus() }}><MessageSquareText size={20}/><span>Ask Stackforger</span></button>
  </div>
}

function Brand() { return <div className="brand"><span><Braces size={19}/></span><b>Stackforge</b></div> }
function PanelTitle({ kicker, title, action }: { kicker: string; title: string; action?: string }) { return <div className="panel-title"><div><span>{kicker}</span><h3>{title}</h3></div>{action && <em>{action}</em>}</div> }
