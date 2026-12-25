import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Activity, Bot, Command, Cpu, GitBranch, KeyRound, Menu, Puzzle, QrCode, Settings,
  ShieldAlert, ShieldCheck, X,
} from 'lucide-react'
import { api, wsUrl } from './api'
import { CommandPalette } from './components/CommandPalette'
import { AgentsView } from './views/AgentsView'
import { ApprovalsView } from './views/ApprovalsView'
import { AuditView } from './views/AuditView'
import { CommandCenter } from './views/CommandCenter'
import { PluginsView } from './views/PluginsView'
import { ProvidersView } from './views/ProvidersView'
import { SecurityView } from './views/SecurityView'
import { SettingsView } from './views/SettingsView'
import { WorkflowsView } from './views/WorkflowsView'
import type {
  AgentRecord, ApprovalItem, NavView, ProvidersState, Telemetry, UiPrefs,
} from './types'

const DEFAULT_PREFS: UiPrefs = {
  theme: 'obsidian',
  accent: '#00d4ff',
  density: 'comfortable',
  fontScale: 'normal',
  showFaceSurface: true,
  showFaceWireframe: true,
  panels: [
    { id: 'avatar', visible: true },
    { id: 'dispatch', visible: true },
    { id: 'agents', visible: true },
    { id: 'telemetry', visible: true },
    { id: 'feed', visible: true },
  ],
}

const NAV_ITEMS: Array<{ id: NavView; label: string; icon: typeof Cpu }> = [
  { id: 'command', label: 'Command Center', icon: Cpu },
  { id: 'agents', label: 'Custom Agents', icon: Bot },
  { id: 'workflows', label: 'Workflows', icon: GitBranch },
  { id: 'providers', label: 'Providers & Keys', icon: KeyRound },
  { id: 'approvals', label: 'Approvals & Undo', icon: ShieldAlert },
  { id: 'audit', label: 'Observability', icon: Activity },
  { id: 'plugins', label: 'Plugins', icon: Puzzle },
  { id: 'security', label: 'Security & Vault', icon: ShieldCheck },
  { id: 'settings', label: 'Settings', icon: Settings },
]

export function App() {
  const [view, setView] = useState<NavView>('command')
  const [mobileNav, setMobileNav] = useState(false)
  const [paletteOpen, setPaletteOpen] = useState(false)
  const [openCreateSignal, setOpenCreateSignal] = useState(0)

  const [assistantName, setAssistantName] = useState('ULTRON')
  const [state, setState] = useState('LISTENING')
  const [speaking, setSpeaking] = useState(false)
  const [muted, setMuted] = useState(false)
  const [audioLevel, setAudioLevel] = useState(0)
  const [visemeOpen, setVisemeOpen] = useState(0)
  const [visemeWide, setVisemeWide] = useState(0)
  const [telemetry, setTelemetry] = useState<Telemetry | null>(null)
  const [logs, setLogs] = useState<Array<{ text: string; ts: number }>>([])
  const [agents, setAgents] = useState<AgentRecord[]>([])
  const [allTools, setAllTools] = useState<string[]>([])
  const [maxConcurrency, setMaxConcurrency] = useState(4)
  const [approvals, setApprovals] = useState<ApprovalItem[]>([])
  const [providersState, setProvidersState] = useState<ProvidersState>({
    active_provider: 'gemini',
    fallback_chain: [],
    vault_encrypted: false,
    providers: [],
  })
  const [uiPrefs, setUiPrefs] = useState<UiPrefs>(DEFAULT_PREFS)
  const [wsConnected, setWsConnected] = useState(false)
  const [qrInfo, setQrInfo] = useState<{ key: string; url: string; auto_login_url: string; manual_url: string } | null>(null)
  const wsRef = useRef<WebSocket | null>(null)

  const refreshAgents = useCallback(async () => {
    const res = await api.get<{ agents: AgentRecord[]; max_concurrency: number; all_tools: string[] }>('/api/agents')
    setAgents(res.agents)
    setMaxConcurrency(res.max_concurrency)
    setAllTools(res.all_tools)
  }, [])

  const refreshProviders = useCallback(async () => {
    const res = await api.get<ProvidersState>('/api/providers')
    setProvidersState(res)
  }, [])

  const refreshApprovals = useCallback(async () => {
    const res = await api.get<{ pending: ApprovalItem[] }>('/api/approvals')
    setApprovals(res.pending)
  }, [])

  useEffect(() => {
    api.get<{
      assistant_name: string
      state: string
      speaking: boolean
      muted: boolean
      logs: Array<{ text: string; ts: number }>
      approvals: ApprovalItem[]
      ui_prefs: UiPrefs
      telemetry: Telemetry
    }>('/api/studio/state')
      .then((snap) => {
        setAssistantName(snap.assistant_name || 'ULTRON')
        setState(snap.state)
        setSpeaking(snap.speaking)
        setMuted(snap.muted)
        setLogs(snap.logs || [])
        setApprovals(snap.approvals || [])
        if (snap.ui_prefs) setUiPrefs(snap.ui_prefs)
        if (snap.telemetry) setTelemetry(snap.telemetry)
      })
      .catch(() => {})
    refreshAgents().catch(() => {})
    refreshProviders().catch(() => {})
  }, [refreshAgents, refreshProviders])

  // Apply theme, accent, density, font scale live
  useEffect(() => {
    const root = document.documentElement
    root.setAttribute('data-theme', uiPrefs.theme)
    root.setAttribute('data-density', uiPrefs.density)
    root.setAttribute('data-font', uiPrefs.fontScale)
    if (uiPrefs.accent) {
      root.style.setProperty('--primary', uiPrefs.accent)
    }
  }, [uiPrefs])

  // Global Ctrl+K shortcut
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setPaletteOpen((v) => !v)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  // Live WebSocket connection with auto-reconnect
  useEffect(() => {
    let closed = false
    let retryTimer: ReturnType<typeof setTimeout> | undefined

    const connect = () => {
      if (closed) return
      const ws = new WebSocket(wsUrl('/ws/studio'))
      wsRef.current = ws
      ws.onopen = () => setWsConnected(true)
      ws.onclose = () => {
        setWsConnected(false)
        if (!closed) retryTimer = setTimeout(connect, 2500)
      }
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data)
          if (msg.type === 'avatar') {
            setAudioLevel(msg.audio_level ?? 0)
            setVisemeOpen(msg.viseme_open ?? 0)
            setVisemeWide(msg.viseme_wide ?? 0)
            setSpeaking(Boolean(msg.speaking))
            setMuted(Boolean(msg.muted))
            if (msg.state) setState(msg.state)
          } else if (msg.type === 'telemetry') {
            setTelemetry(msg.data)
          } else if (msg.type === 'state') {
            setState(msg.state)
            setSpeaking(Boolean(msg.speaking))
            setMuted(Boolean(msg.muted))
          } else if (msg.type === 'log') {
            setLogs((prev) => [...prev.slice(-119), msg.entry])
          } else if (msg.type === 'agents_sync') {
            setAgents(msg.agents || [])
          } else if (msg.type === 'agent_update') {
            const updated: AgentRecord = msg.agent
            setAgents((prev) => {
              const idx = prev.findIndex((a) => a.id === updated.id)
              if (idx === -1) return [...prev, updated]
              const copy = [...prev]
              copy[idx] = updated
              return copy
            })
          } else if (msg.type === 'approvals') {
            setApprovals(msg.items || [])
          }
        } catch { /* ignore malformed frame */ }
      }
    }
    connect()
    return () => {
      closed = true
      if (retryTimer) clearTimeout(retryTimer)
      wsRef.current?.close()
    }
  }, [])

  const updatePrefs = async (patch: Partial<UiPrefs>) => {
    const next = { ...uiPrefs, ...patch }
    setUiPrefs(next)
    await api.put('/api/settings/ui', patch).catch(() => {})
  }

  const sendCommand = async (text: string) => {
    await api.post('/api/studio/command', { text })
  }

  const toggleMute = async () => {
    const res = await api.post<{ muted: boolean }>('/api/studio/control', { action: 'toggle_mute' })
    setMuted(res.muted)
  }

  const interrupt = async () => {
    await api.post('/api/studio/control', { action: 'interrupt' })
  }

  const demoSpeak = async () => {
    const res = await api.post<{ speaking: boolean }>('/api/studio/control', { action: 'demo_speak' })
    setSpeaking(res.speaking)
    setState(res.speaking ? 'SPEAKING' : 'LISTENING')
  }

  const openQr = async () => {
    const res = await api.get<{ key: string; url: string; auto_login_url: string; manual_url: string }>('/api/studio/remote-key')
    setQrInfo(res)
  }

  const cycleTheme = () => {
    const order: UiPrefs['theme'][] = ['obsidian', 'midnight', 'slate', 'light']
    const next = order[(order.indexOf(uiPrefs.theme) + 1) % order.length]
    updatePrefs({ theme: next })
  }

  return (
    <div className="h-screen flex overflow-hidden" style={{ background: 'var(--bg)', color: 'var(--text)' }}>
      {/* Mobile Drawer Backdrop */}
      {mobileNav && (
        <div className="fixed inset-0 z-30 lg:hidden" style={{ background: 'rgba(0,0,0,0.6)' }} onClick={() => setMobileNav(false)} />
      )}

      {/* Left Navigation Rail */}
      <aside
        className={`fixed lg:static inset-y-0 left-0 z-40 w-60 flex flex-col shrink-0 transition-transform lg:translate-x-0 ${mobileNav ? 'translate-x-0' : '-translate-x-full'}`}
        style={{ background: 'var(--surface)', borderRight: '1px solid var(--border)' }}
      >
        <div className="h-14 px-4 flex items-center justify-between" style={{ borderBottom: '1px solid var(--border)' }}>
          <div className="flex items-center gap-2.5">
            <div
              className="w-7 h-7 rounded-lg flex items-center justify-center font-mono-tech font-bold text-xs"
              style={{ background: 'var(--primary)', color: 'var(--primary-fg)' }}
            >
              U
            </div>
            <div>
              <div className="text-sm font-bold tracking-wide leading-tight">{assistantName}</div>
              <div className="text-[10px] font-mono-tech leading-tight" style={{ color: 'var(--text-dim)' }}>
                Enterprise v2.0
              </div>
            </div>
          </div>
          <button className="lg:hidden cursor-pointer" onClick={() => setMobileNav(false)} aria-label="Close menu">
            <X size={18} />
          </button>
        </div>

        <nav className="flex-1 p-2.5 flex flex-col gap-1 overflow-y-auto" aria-label="Main navigation">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
            const active = view === id
            return (
              <button
                key={id}
                onClick={() => { setView(id); setMobileNav(false) }}
                className="flex items-center justify-between gap-2.5 px-3 py-2 rounded-lg text-sm font-medium cursor-pointer transition-colors"
                style={{
                  background: active ? 'var(--surface-hover)' : 'transparent',
                  color: active ? 'var(--primary)' : 'var(--text-muted)',
                  border: active ? '1px solid var(--border-strong)' : '1px solid transparent',
                }}
              >
                <span className="flex items-center gap-2.5">
                  <Icon size={16} />
                  {label}
                </span>
                {id === 'approvals' && approvals.length > 0 && (
                  <span className="font-mono-tech text-[10px] px-1.5 py-0.5 rounded-full font-semibold" style={{ background: 'var(--accent)', color: '#fff' }}>
                    {approvals.length}
                  </span>
                )}
              </button>
            )
          })}
        </nav>

        <div className="p-3 text-[11px] flex flex-col gap-1.5" style={{ borderTop: '1px solid var(--border)', color: 'var(--text-muted)' }}>
          <div className="flex items-center justify-between">
            <span>Backend link</span>
            <span className="font-mono-tech" style={{ color: wsConnected ? 'var(--success)' : 'var(--danger)' }}>
              {wsConnected ? 'Live' : 'Reconnecting'}
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span>Hybrid core</span>
            <span className="font-mono-tech" style={{ color: telemetry?.rust_native ? 'var(--primary)' : 'var(--text-dim)' }}>
              {telemetry?.rust_native ? 'Py + Rust' : 'Python'}
            </span>
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <header className="h-14 px-4 flex items-center justify-between gap-3 shrink-0" style={{ background: 'var(--surface)', borderBottom: '1px solid var(--border)' }}>
          <div className="flex items-center gap-3 min-w-0">
            <button className="lg:hidden cursor-pointer" onClick={() => setMobileNav(true)} aria-label="Open menu">
              <Menu size={19} />
            </button>
            <button
              onClick={() => setPaletteOpen(true)}
              className="ul-btn text-xs py-1.5 px-3 flex items-center gap-2"
              style={{ color: 'var(--text-muted)' }}
            >
              <Command size={13} />
              <span className="hidden sm:inline">Search commands...</span>
              <kbd className="font-mono-tech text-[10px] px-1.5 py-0.5 rounded" style={{ background: 'var(--bg)', border: '1px solid var(--border)' }}>
                Ctrl+K
              </kbd>
            </button>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <button
              onClick={() => setView('providers')}
              className="ul-surface-2 rounded-full px-3 py-1 text-[11px] font-mono-tech cursor-pointer hidden sm:flex items-center gap-1.5"
              title="Active LLM Provider"
            >
              <span className="w-2 h-2 rounded-full" style={{ background: 'var(--success)' }} />
              {providersState.active_provider}
            </button>
            <button onClick={openQr} className="ul-btn py-1.5 px-2.5 text-xs" title="Remote phone pairing">
              <QrCode size={14} />
            </button>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-4 lg:p-6">
          <div className="max-w-7xl mx-auto">
            {view === 'command' && (
              <CommandCenter
                assistantName={assistantName}
                state={state}
                speaking={speaking}
                muted={muted}
                audioLevel={audioLevel}
                visemeOpen={visemeOpen}
                visemeWide={visemeWide}
                telemetry={telemetry}
                agents={agents}
                logs={logs}
                uiPrefs={uiPrefs}
                onNavigate={setView}
                onSendCommand={sendCommand}
                onToggleMute={toggleMute}
                onInterrupt={interrupt}
                onDemoSpeak={demoSpeak}
                onOpenQr={openQr}
              />
            )}
            {view === 'agents' && (
              <AgentsView
                agents={agents}
                allTools={allTools}
                maxConcurrency={maxConcurrency}
                providers={providersState.providers}
                onRefresh={refreshAgents}
                openCreateSignal={openCreateSignal}
              />
            )}
            {view === 'workflows' && <WorkflowsView agents={agents} />}
            {view === 'providers' && <ProvidersView state={providersState} onRefresh={refreshProviders} />}
            {view === 'approvals' && <ApprovalsView approvals={approvals} onRefresh={refreshApprovals} />}
            {view === 'audit' && <AuditView />}
            {view === 'plugins' && <PluginsView />}
            {view === 'security' && <SecurityView />}
            {view === 'settings' && <SettingsView uiPrefs={uiPrefs} onUpdatePrefs={updatePrefs} onOpenQr={openQr} />}
          </div>
        </main>
      </div>

      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        onNavigate={setView}
        onToggleTheme={cycleTheme}
        onToggleMute={toggleMute}
        onOpenNewAgent={() => setOpenCreateSignal((n) => n + 1)}
        onToggleDemoSpeak={demoSpeak}
      />

      {qrInfo && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ background: 'rgba(0,0,0,0.68)' }} onClick={() => setQrInfo(null)}>
          <div className="w-full max-w-sm ul-card flex flex-col gap-3" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold">Pair Mobile Remote</h2>
              <button onClick={() => setQrInfo(null)} className="cursor-pointer"><X size={18} /></button>
            </div>
            <p className="text-xs" style={{ color: 'var(--text-muted)' }}>
              Open the URL below on your phone (same Wi-Fi) and enter the one-time pairing code:
            </p>
            <div className="ul-surface-2 rounded-lg p-3 text-center">
              <div className="text-[11px]" style={{ color: 'var(--text-dim)' }}>One-time PIN</div>
              <div className="font-mono-tech text-2xl font-bold tracking-[0.22em] mt-1" style={{ color: 'var(--primary)' }}>
                {qrInfo.key}
              </div>
            </div>
            <div className="font-mono-tech text-xs break-all p-2.5 rounded ul-surface-2" style={{ color: 'var(--text-muted)' }}>
              {qrInfo.url}
            </div>
            <p className="text-[11px]" style={{ color: 'var(--text-dim)' }}>
              Manual HTTPS entry: {qrInfo.manual_url}
            </p>
          </div>
        </div>
      )}
    </div>
  )
}
