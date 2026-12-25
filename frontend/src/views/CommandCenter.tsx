import { useState } from 'react'
import {
  Activity, ArrowRight, Cpu, HardDrive, Mic, MicOff, Play, QrCode, Send, Square, Volume2,
} from 'lucide-react'
import { api } from '../api'
import { HoloAvatarCanvas } from '../components/HoloAvatarCanvas'
import { AgentIcon, stateBadgeStyle } from '../components/AgentIcon'
import type { AgentRecord, NavView, Telemetry, UiPrefs } from '../types'

interface Props {
  assistantName: string
  state: string
  speaking: boolean
  muted: boolean
  audioLevel: number
  visemeOpen: number
  visemeWide: number
  telemetry: Telemetry | null
  agents: AgentRecord[]
  logs: Array<{ text: string; ts: number }>
  uiPrefs: UiPrefs
  onNavigate: (v: NavView) => void
  onSendCommand: (text: string) => Promise<void>
  onToggleMute: () => Promise<void>
  onInterrupt: () => Promise<void>
  onDemoSpeak: () => Promise<void>
  onOpenQr: () => void
}

export function CommandCenter({
  assistantName, state, speaking, muted, audioLevel, visemeOpen, visemeWide,
  telemetry, agents, logs, uiPrefs, onNavigate, onSendCommand, onToggleMute,
  onInterrupt, onDemoSpeak, onOpenQr,
}: Props) {
  const [cmd, setCmd] = useState('')
  const [sending, setSending] = useState(false)
  const [swarmGoal, setSwarmGoal] = useState('')
  const [swarmMsg, setSwarmMsg] = useState('')

  const visibleSet = new Set(uiPrefs.panels.filter((p) => p.visible).map((p) => p.id))
  const workingCount = agents.filter((a) => a.state === 'WORKING').length

  const submitCommand = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!cmd.trim() || sending) return
    setSending(true)
    try {
      await onSendCommand(cmd.trim())
      setCmd('')
    } finally {
      setSending(false)
    }
  }

  const runSwarm = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!swarmGoal.trim()) return
    setSwarmMsg('Splitting task across agents...')
    try {
      const res = await api.post<{ ok: boolean; started: Array<{ agent: string }> }>('/api/agents/swarm', { goal: swarmGoal.trim() })
      setSwarmMsg(`Dispatched in parallel to ${res.started.map((s) => s.agent).join(', ') || 'no agents'}.`)
      setSwarmGoal('')
    } catch (err) {
      setSwarmMsg((err as Error).message)
    }
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
      {/* Left Hero Column — Signature Holographic 3D Face */}
      {visibleSet.has('avatar') && (
        <section className="lg:col-span-5 ul-card flex flex-col gap-3">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold">{assistantName} Live Avatar</h2>
              <p className="text-xs" style={{ color: 'var(--text-muted)' }}>
                Real-time viseme lip-sync & acoustic waveform
              </p>
            </div>
            <button onClick={onDemoSpeak} className="ul-btn text-xs py-1 px-2.5" title="Preview speaking animation">
              <Volume2 size={14} /> {speaking ? 'Stop preview' : 'Preview speech'}
            </button>
          </div>
          <div className="rounded-xl overflow-hidden" style={{ border: '1px solid var(--border)' }}>
            <HoloAvatarCanvas
              state={state}
              speaking={speaking}
              muted={muted}
              audioLevel={audioLevel}
              visemeOpen={visemeOpen}
              visemeWide={visemeWide}
              primaryColor={uiPrefs.accent || '#00d4ff'}
              accentColor="#ff6b00"
              showSurface={uiPrefs.showFaceSurface}
              showWireframe={uiPrefs.showFaceWireframe}
              height={375}
            />
          </div>
          <div className="flex flex-wrap gap-2">
            <button onClick={onToggleMute} className={`ul-btn flex-1 ${muted ? 'ul-btn-danger' : ''}`}>
              {muted ? <MicOff size={15} /> : <Mic size={15} />}
              {muted ? 'Unmute mic' : 'Mute mic'}
            </button>
            <button onClick={onInterrupt} className="ul-btn flex-1">
              <Square size={14} /> Interrupt
            </button>
            <button onClick={onOpenQr} className="ul-btn" title="Pair phone remote control">
              <QrCode size={15} /> Phone
            </button>
          </div>
        </section>
      )}

      {/* Right Column — Console, Telemetry, Live Agents */}
      <div className={`${visibleSet.has('avatar') ? 'lg:col-span-7' : 'lg:col-span-12'} flex flex-col gap-4`}>
        {visibleSet.has('telemetry') && telemetry && (
          <section className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="ul-card">
              <div className="flex items-center gap-1.5 text-xs" style={{ color: 'var(--text-muted)' }}>
                <Cpu size={13} /> CPU
              </div>
              <div className="font-mono-tech text-xl font-semibold mt-1">{Math.round(telemetry.cpu_percent)}%</div>
              <div className="h-1.5 rounded-full mt-2 overflow-hidden" style={{ background: 'var(--surface-2)' }}>
                <div className="h-full rounded-full" style={{ width: `${Math.min(100, telemetry.cpu_percent)}%`, background: 'var(--primary)' }} />
              </div>
            </div>
            <div className="ul-card">
              <div className="flex items-center gap-1.5 text-xs" style={{ color: 'var(--text-muted)' }}>
                <Activity size={13} /> RAM
              </div>
              <div className="font-mono-tech text-xl font-semibold mt-1">{Math.round(telemetry.ram_percent)}%</div>
              <div className="text-[11px] mt-1 font-mono-tech" style={{ color: 'var(--text-dim)' }}>
                {telemetry.ram_used_gb} / {telemetry.ram_total_gb} GB
              </div>
            </div>
            <div className="ul-card">
              <div className="flex items-center gap-1.5 text-xs" style={{ color: 'var(--text-muted)' }}>
                <HardDrive size={13} /> Storage
              </div>
              <div className="font-mono-tech text-xl font-semibold mt-1">{Math.round(telemetry.disk_percent)}%</div>
              <div className="text-[11px] mt-1 font-mono-tech" style={{ color: 'var(--text-dim)' }}>
                {telemetry.disk_free_gb} GB free
              </div>
            </div>
            <div className="ul-card">
              <div className="text-xs" style={{ color: 'var(--text-muted)' }}>Hybrid Backend</div>
              <div className="text-sm font-semibold mt-1" style={{ color: telemetry.rust_native ? 'var(--success)' : 'var(--warning)' }}>
                {telemetry.rust_native ? `Python + Rust v${telemetry.rust_version}` : 'Python Fallback'}
              </div>
              <div className="text-[11px] mt-1 font-mono-tech" style={{ color: 'var(--text-dim)' }}>
                Py {telemetry.python}
              </div>
            </div>
          </section>
        )}

        {visibleSet.has('dispatch') && (
          <section className="ul-card flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold">Command & Swarm Dispatch</h2>
              <span className="text-xs font-mono-tech" style={{ color: 'var(--text-muted)' }}>
                {workingCount} / {agents.length} agents working
              </span>
            </div>
            <form onSubmit={submitCommand} className="flex gap-2">
              <input
                value={cmd}
                onChange={(e) => setCmd(e.target.value)}
                placeholder={`Send a command to ${assistantName}...`}
                className="ul-input flex-1"
              />
              <button type="submit" disabled={sending || !cmd.trim()} className="ul-btn ul-btn-primary">
                <Send size={14} /> Send
              </button>
            </form>
            <form onSubmit={runSwarm} className="flex flex-col sm:flex-row gap-2">
              <input
                value={swarmGoal}
                onChange={(e) => setSwarmGoal(e.target.value)}
                placeholder="Supervisor mode: describe one big goal to split across agents in parallel..."
                className="ul-input flex-1"
              />
              <button type="submit" disabled={!swarmGoal.trim()} className="ul-btn">
                <Play size={14} /> Run swarm
              </button>
            </form>
            {swarmMsg && <p className="text-xs" style={{ color: 'var(--primary)' }}>{swarmMsg}</p>}
          </section>
        )}

        {visibleSet.has('feed') && (
          <section className="ul-card flex flex-col gap-2">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold">Live Activity Log</h2>
              <button onClick={() => onNavigate('audit')} className="text-xs flex items-center gap-1 cursor-pointer" style={{ color: 'var(--primary)' }}>
                Full audit log <ArrowRight size={12} />
              </button>
            </div>
            <div
              className="font-mono-tech text-xs rounded-lg p-3 overflow-y-auto flex flex-col gap-1.5"
              style={{ background: 'var(--bg)', border: '1px solid var(--border)', height: '165px' }}
            >
              {logs.length === 0 ? (
                <div style={{ color: 'var(--text-dim)' }}>Ready. Commands, tool outcomes, and agent updates appear here live.</div>
              ) : (
                logs.slice(-30).reverse().map((l, i) => (
                  <div key={`${l.ts}-${i}`} className="leading-relaxed break-words">
                    <span style={{ color: 'var(--text-dim)' }}>
                      {new Date(l.ts * 1000).toLocaleTimeString([], { hour12: false })}
                    </span>{' '}
                    <span style={{ color: l.text.startsWith('ERR') ? 'var(--danger)' : l.text.startsWith('YOU:') ? 'var(--primary)' : 'var(--text)' }}>
                      {l.text}
                    </span>
                  </div>
                ))
              )}
            </div>
          </section>
        )}
      </div>

      {/* Bottom Live Agents Strip */}
      {visibleSet.has('agents') && (
        <section className="lg:col-span-12 ul-card">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold">Active Agent Roster ({agents.length})</h2>
            <button onClick={() => onNavigate('agents')} className="ul-btn text-xs py-1 px-2.5">
              Manage & Create Agents <ArrowRight size={12} />
            </button>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {agents.map((a) => {
              const badge = stateBadgeStyle(a.state)
              return (
                <div key={a.id} className="ul-surface-2 rounded-lg p-3 flex flex-col gap-2">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <div className="w-8 h-8 rounded-lg flex items-center justify-center shrink-0" style={{ background: `${a.color}1f`, border: `1px solid ${a.color}55` }}>
                        <AgentIcon name={a.avatar_icon} color={a.color} size={16} />
                      </div>
                      <div className="min-w-0">
                        <div className="text-sm font-semibold truncate">{a.name}</div>
                        <div className="text-[11px] truncate" style={{ color: 'var(--text-muted)' }}>{a.role}</div>
                      </div>
                    </div>
                    <span className="text-[11px] font-medium px-2 py-0.5 rounded-full shrink-0" style={{ color: badge.color, background: badge.bg }}>
                      {badge.label}
                    </span>
                  </div>
                  <p className="text-xs line-clamp-2" style={{ color: 'var(--text-dim)' }}>
                    {a.status_message || a.ambient_thought}
                  </p>
                </div>
              )
            })}
          </div>
        </section>
      )}
    </div>
  )
}
