import { useState } from 'react'
import {
  Copy, History, Layers, Pause, Play, Plus, RotateCcw, Send, Sliders, Square, Trash2, X,
} from 'lucide-react'
import { api } from '../api'
import { AgentIcon, ICON_OPTIONS, stateBadgeStyle } from '../components/AgentIcon'
import type { AgentRecord, ProviderRecord } from '../types'

interface Props {
  agents: AgentRecord[]
  allTools: string[]
  maxConcurrency: number
  providers: ProviderRecord[]
  onRefresh: () => Promise<void>
  openCreateSignal: number
}

const COLOR_PRESETS = ['#00d4ff', '#00ff88', '#ffcc00', '#ff6b00', '#38bdf8', '#f43f5e', '#10b981', '#eab308']

const emptyDraft = () => ({
  id: '',
  name: '',
  role: '',
  specialty: '',
  color: '#00d4ff',
  avatar_icon: 'bot',
  system_instruction: '',
  provider_id: 'default',
  model: '',
  allowed_tools: ['*'],
  allowed_paths: '',
  blocked_commands: '',
  memory_scope: 'private' as 'private' | 'shared',
  max_iterations: 8,
  enabled: true,
})

export function AgentsView({ agents, allTools, maxConcurrency, providers, onRefresh, openCreateSignal }: Props) {
  const [modalOpen, setModalOpen] = useState(false)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [draft, setDraft] = useState(emptyDraft())
  const [error, setError] = useState('')
  const [taskInputs, setTaskInputs] = useState<Record<string, string>>({})
  const [historyAgent, setHistoryAgent] = useState<AgentRecord | null>(null)
  const [batchOpen, setBatchOpen] = useState(false)
  const [batchTask, setBatchTask] = useState('')
  const [batchTargets, setBatchTargets] = useState<string[]>([])
  const [lastSignal, setLastSignal] = useState(openCreateSignal)

  if (openCreateSignal !== lastSignal) {
    setLastSignal(openCreateSignal)
    setEditingId(null)
    setDraft(emptyDraft())
    setError('')
    setModalOpen(true)
  }

  const openCreate = () => {
    setEditingId(null)
    setDraft(emptyDraft())
    setError('')
    setModalOpen(true)
  }

  const openEdit = (a: AgentRecord) => {
    setEditingId(a.id)
    setDraft({
      id: a.id,
      name: a.name,
      role: a.role,
      specialty: a.specialty,
      color: a.color,
      avatar_icon: a.avatar_icon || 'bot',
      system_instruction: a.system_instruction,
      provider_id: a.provider_id || 'default',
      model: a.model || '',
      allowed_tools: a.allowed_tools?.length ? a.allowed_tools : ['*'],
      allowed_paths: (a.allowed_paths || []).join('\n'),
      blocked_commands: (a.blocked_commands || []).join('\n'),
      memory_scope: a.memory_scope || 'private',
      max_iterations: a.max_iterations || 6,
      enabled: a.enabled,
    })
    setError('')
    setModalOpen(true)
  }

  const saveAgent = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    const payload = {
      name: draft.name.trim(),
      role: draft.role.trim() || 'Specialist',
      specialty: draft.specialty.trim(),
      color: draft.color,
      avatar_icon: draft.avatar_icon,
      system_instruction: draft.system_instruction.trim() || `You are ${draft.name.trim()}, a dedicated AI specialist.`,
      provider_id: draft.provider_id,
      model: draft.model.trim(),
      allowed_tools: draft.allowed_tools.length ? draft.allowed_tools : ['*'],
      allowed_paths: draft.allowed_paths.split('\n').map((s) => s.trim()).filter(Boolean),
      blocked_commands: draft.blocked_commands.split('\n').map((s) => s.trim()).filter(Boolean),
      memory_scope: draft.memory_scope,
      max_iterations: Number(draft.max_iterations) || 6,
      enabled: draft.enabled,
    }
    try {
      if (editingId) {
        await api.put(`/api/agents/${editingId}`, payload)
      } else {
        await api.post('/api/agents', payload)
      }
      setModalOpen(false)
      await onRefresh()
    } catch (err) {
      setError((err as Error).message)
    }
  }

  const toggleTool = (tool: string) => {
    setDraft((prev) => {
      if (tool === '*') return { ...prev, allowed_tools: ['*'] }
      const base = prev.allowed_tools.filter((t) => t !== '*')
      const next = base.includes(tool) ? base.filter((t) => t !== tool) : [...base, tool]
      return { ...prev, allowed_tools: next.length ? next : ['*'] }
    })
  }

  const dispatchOne = async (agentId: string) => {
    const task = (taskInputs[agentId] || '').trim()
    if (!task) return
    await api.post(`/api/agents/${agentId}/dispatch`, { task, queue_if_busy: true })
    setTaskInputs((p) => ({ ...p, [agentId]: '' }))
    await onRefresh()
  }

  const controlAgent = async (agentId: string, action: 'pause' | 'resume' | 'cancel' | 'retry') => {
    await api.post(`/api/agents/${agentId}/control`, { action })
    await onRefresh()
  }

  const dispatchBatch = async () => {
    if (!batchTask.trim() || batchTargets.length === 0) return
    await api.post('/api/agents/parallel', {
      assignments: batchTargets.map((agent) => ({ agent, task: batchTask.trim() })),
    })
    setBatchTask('')
    setBatchTargets([])
    setBatchOpen(false)
    await onRefresh()
  }

  const updateConcurrency = async (n: number) => {
    await api.put('/api/agents/settings/concurrency', { max_concurrency: n })
    await onRefresh()
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold">Custom Agents & Parallel Execution</h1>
          <p className="text-xs" style={{ color: 'var(--text-muted)' }}>
            Create unlimited dedicated agents with custom prompts, LLM providers (incl. FreeLLMAPI), tool permissions, and parallel worker queues.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="ul-surface-2 rounded-lg px-3 py-1.5 flex items-center gap-2 text-xs">
            <Sliders size={13} style={{ color: 'var(--primary)' }} />
            <span>Max parallel:</span>
            <select
              value={maxConcurrency}
              onChange={(e) => updateConcurrency(Number(e.target.value))}
              className="bg-transparent font-mono-tech font-semibold outline-none cursor-pointer"
              aria-label="Max concurrent agents"
            >
              {[1, 2, 3, 4, 6, 8, 12, 16].map((n) => (
                <option key={n} value={n} style={{ background: '#0b1520', color: '#dff6ff' }}>{n}</option>
              ))}
            </select>
          </div>
          <button onClick={() => setBatchOpen((v) => !v)} className="ul-btn">
            <Layers size={14} /> Parallel batch
          </button>
          <button onClick={openCreate} className="ul-btn ul-btn-primary">
            <Plus size={15} /> Create agent
          </button>
        </div>
      </div>

      {batchOpen && (
        <div className="ul-card flex flex-col gap-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">Run one task across multiple agents simultaneously</h2>
            <button onClick={() => setBatchOpen(false)} className="cursor-pointer" aria-label="Close batch panel">
              <X size={16} />
            </button>
          </div>
          <div className="flex flex-wrap gap-2">
            {agents.filter((a) => a.enabled).map((a) => {
              const selected = batchTargets.includes(a.name)
              return (
                <button
                  key={a.id}
                  onClick={() => setBatchTargets((prev) => selected ? prev.filter((x) => x !== a.name) : [...prev, a.name])}
                  className="ul-btn text-xs py-1 px-2.5"
                  style={selected ? { borderColor: a.color, background: `${a.color}22`, color: 'var(--text)' } : undefined}
                >
                  <AgentIcon name={a.avatar_icon} color={a.color} size={13} /> {a.name}
                </button>
              )
            })}
          </div>
          <div className="flex gap-2">
            <input
              value={batchTask}
              onChange={(e) => setBatchTask(e.target.value)}
              placeholder="Enter task to run in parallel on selected agents..."
              className="ul-input flex-1"
            />
            <button onClick={dispatchBatch} disabled={!batchTask.trim() || batchTargets.length === 0} className="ul-btn ul-btn-primary">
              <Play size={14} /> Launch {batchTargets.length}
            </button>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {agents.map((a) => {
          const badge = stateBadgeStyle(a.state)
          const isBusy = a.state === 'WORKING'
          const isPaused = a.state === 'PAUSED'
          return (
            <article key={a.id} className="ul-card flex flex-col gap-3" style={{ opacity: a.enabled ? 1 : 0.6 }}>
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2.5 min-w-0">
                  <div
                    className="w-10 h-10 rounded-lg flex items-center justify-center shrink-0"
                    style={{ background: `${a.color}1e`, border: `1px solid ${a.color}55` }}
                  >
                    <AgentIcon name={a.avatar_icon} color={a.color} size={19} />
                  </div>
                  <div className="min-w-0">
                    <div className="font-semibold text-sm truncate">{a.name}</div>
                    <div className="text-xs truncate" style={{ color: 'var(--text-muted)' }}>{a.role}</div>
                  </div>
                </div>
                <span className="text-[11px] font-medium px-2 py-0.5 rounded-full shrink-0" style={{ color: badge.color, background: badge.bg }}>
                  {badge.label}{a.queued_count > 0 ? ` (+${a.queued_count})` : ''}
                </span>
              </div>

              <div className="text-xs flex flex-wrap gap-1.5">
                <span className="font-mono-tech px-2 py-0.5 rounded ul-surface-2" style={{ color: 'var(--text-muted)' }}>
                  {a.provider_id === 'default' ? 'Default LLM' : a.provider_id}{a.model ? ` · ${a.model}` : ''}
                </span>
                <span className="px-2 py-0.5 rounded ul-surface-2" style={{ color: 'var(--text-muted)' }}>
                  {a.memory_scope === 'shared' ? 'Shared mem' : 'Private mem'}
                </span>
                <span className="px-2 py-0.5 rounded ul-surface-2" style={{ color: 'var(--text-muted)' }}>
                  {a.allowed_tools.includes('*') ? 'All tools' : `${a.allowed_tools.length} tools`}
                </span>
              </div>

              <p className="text-xs min-h-[2.4rem] line-clamp-2" style={{ color: 'var(--text-dim)' }}>
                {a.status_message || a.latest_result || a.specialty || a.ambient_thought}
              </p>

              <div className="flex gap-2">
                <input
                  value={taskInputs[a.id] || ''}
                  onChange={(e) => setTaskInputs((p) => ({ ...p, [a.id]: e.target.value }))}
                  onKeyDown={(e) => { if (e.key === 'Enter') dispatchOne(a.id) }}
                  placeholder={`Assign task to ${a.name}...`}
                  className="ul-input flex-1 text-xs py-1.5"
                />
                <button
                  onClick={() => dispatchOne(a.id)}
                  disabled={!a.enabled || !(taskInputs[a.id] || '').trim()}
                  className="ul-btn ul-btn-primary py-1.5 px-2.5"
                  aria-label={`Dispatch task to ${a.name}`}
                >
                  <Send size={13} />
                </button>
              </div>

              <div className="flex items-center justify-between gap-1 pt-2" style={{ borderTop: '1px solid var(--border)' }}>
                <div className="flex gap-1">
                  {isBusy && (
                    <button onClick={() => controlAgent(a.id, 'pause')} className="ul-btn py-1 px-2 text-xs" title="Pause">
                      <Pause size={12} />
                    </button>
                  )}
                  {isPaused && (
                    <button onClick={() => controlAgent(a.id, 'resume')} className="ul-btn py-1 px-2 text-xs" title="Resume">
                      <Play size={12} />
                    </button>
                  )}
                  {(isBusy || isPaused) && (
                    <button onClick={() => controlAgent(a.id, 'cancel')} className="ul-btn ul-btn-danger py-1 px-2 text-xs" title="Cancel">
                      <Square size={12} />
                    </button>
                  )}
                  {!isBusy && !isPaused && a.current_task && (
                    <button onClick={() => controlAgent(a.id, 'retry')} className="ul-btn py-1 px-2 text-xs" title="Retry last task">
                      <RotateCcw size={12} />
                    </button>
                  )}
                  <button onClick={() => setHistoryAgent(a)} className="ul-btn py-1 px-2 text-xs" title="History & steps">
                    <History size={12} /> {a.history.length}
                  </button>
                </div>
                <div className="flex gap-1">
                  <button onClick={() => openEdit(a)} className="ul-btn py-1 px-2 text-xs">Edit</button>
                  <button
                    onClick={async () => { await api.post(`/api/agents/${a.id}/duplicate`); await onRefresh() }}
                    className="ul-btn py-1 px-2 text-xs"
                    title="Duplicate"
                  >
                    <Copy size={12} />
                  </button>
                  <button
                    onClick={async () => {
                      if (confirm(`Delete agent '${a.name}'?`)) {
                        await api.del(`/api/agents/${a.id}`)
                        await onRefresh()
                      }
                    }}
                    className="ul-btn ul-btn-danger py-1 px-2 text-xs"
                    title="Delete"
                  >
                    <Trash2 size={12} />
                  </button>
                </div>
              </div>
            </article>
          )
        })}
      </div>

      {/* Create / Edit Agent Modal */}
      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ background: 'rgba(0,0,0,0.68)' }}>
          <form
            onSubmit={saveAgent}
            className="w-full max-w-2xl max-h-[90vh] overflow-y-auto ul-card flex flex-col gap-4"
            style={{ borderColor: 'var(--border-strong)' }}
          >
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold">{editingId ? `Edit Agent: ${draft.name}` : 'Create Custom Agent'}</h2>
              <button type="button" onClick={() => setModalOpen(false)} className="cursor-pointer" aria-label="Close modal">
                <X size={18} />
              </button>
            </div>
            {error && <div className="text-xs p-2.5 rounded-lg" style={{ background: 'rgba(255,51,85,0.14)', color: 'var(--danger)' }}>{error}</div>}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <label className="flex flex-col gap-1 text-xs">
                <span>Agent Name *</span>
                <input className="ul-input" value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} placeholder="e.g. Jarvis QA" required />
              </label>
              <label className="flex flex-col gap-1 text-xs">
                <span>Role / Title</span>
                <input className="ul-input" value={draft.role} onChange={(e) => setDraft({ ...draft, role: e.target.value })} placeholder="e.g. Security Reviewer" />
              </label>
              <label className="flex flex-col gap-1 text-xs sm:col-span-2">
                <span>Specialty</span>
                <input className="ul-input" value={draft.specialty} onChange={(e) => setDraft({ ...draft, specialty: e.target.value })} placeholder="Short summary of what this agent handles best" />
              </label>
              <label className="flex flex-col gap-1 text-xs">
                <span>LLM Provider</span>
                <select className="ul-input" value={draft.provider_id} onChange={(e) => setDraft({ ...draft, provider_id: e.target.value })}>
                  <option value="default">Default active provider</option>
                  {providers.map((p) => (
                    <option key={p.id} value={p.id}>{p.name} ({p.default_model})</option>
                  ))}
                </select>
              </label>
              <label className="flex flex-col gap-1 text-xs">
                <span>Model Override (optional)</span>
                <input className="ul-input font-mono-tech" value={draft.model} onChange={(e) => setDraft({ ...draft, model: e.target.value })} placeholder="e.g. auto:smart, gpt-4o-mini" />
              </label>
              <label className="flex flex-col gap-1 text-xs">
                <span>Memory Scope</span>
                <select className="ul-input" value={draft.memory_scope} onChange={(e) => setDraft({ ...draft, memory_scope: e.target.value as 'private' | 'shared' })}>
                  <option value="private">Private (isolated history)</option>
                  <option value="shared">Shared (reads team context)</option>
                </select>
              </label>
              <label className="flex flex-col gap-1 text-xs">
                <span>Max ReAct Steps (1–25)</span>
                <input type="number" min={1} max={25} className="ul-input font-mono-tech" value={draft.max_iterations} onChange={(e) => setDraft({ ...draft, max_iterations: Number(e.target.value) })} />
              </label>
            </div>

            <div className="flex flex-col gap-1.5 text-xs">
              <span>Icon & Accent Color</span>
              <div className="flex flex-wrap gap-1.5">
                {ICON_OPTIONS.map((ic) => (
                  <button
                    type="button"
                    key={ic}
                    onClick={() => setDraft({ ...draft, avatar_icon: ic })}
                    className="ul-btn p-2"
                    style={draft.avatar_icon === ic ? { borderColor: draft.color, background: `${draft.color}22` } : undefined}
                  >
                    <AgentIcon name={ic} color={draft.color} size={15} />
                  </button>
                ))}
                <div className="w-px mx-1" style={{ background: 'var(--border)' }} />
                {COLOR_PRESETS.map((c) => (
                  <button
                    type="button"
                    key={c}
                    onClick={() => setDraft({ ...draft, color: c })}
                    className="w-7 h-7 rounded-full cursor-pointer"
                    style={{ background: c, outline: draft.color === c ? '2px solid var(--text)' : 'none', outlineOffset: 2 }}
                    aria-label={`Color ${c}`}
                  />
                ))}
              </div>
            </div>

            <label className="flex flex-col gap-1 text-xs">
              <span>System Prompt / Persona</span>
              <textarea
                rows={4}
                className="ul-input"
                value={draft.system_instruction}
                onChange={(e) => setDraft({ ...draft, system_instruction: e.target.value })}
                placeholder="Define how this agent thinks, formats output, and handles verification..."
              />
            </label>

            <div className="flex flex-col gap-1.5 text-xs">
              <span>Allowed Tools (RBAC Permission Scope)</span>
              <div className="flex flex-wrap gap-1.5">
                <button
                  type="button"
                  onClick={() => toggleTool('*')}
                  className="ul-btn text-xs py-1 px-2.5"
                  style={draft.allowed_tools.includes('*') ? { borderColor: 'var(--primary)', background: 'rgba(0,212,255,0.16)' } : undefined}
                >
                  All tools (*)
                </button>
                {allTools.map((t) => {
                  const on = !draft.allowed_tools.includes('*') && draft.allowed_tools.includes(t)
                  return (
                    <button
                      type="button"
                      key={t}
                      onClick={() => toggleTool(t)}
                      className="ul-btn text-xs py-1 px-2.5 font-mono-tech"
                      style={on ? { borderColor: 'var(--primary)', background: 'rgba(0,212,255,0.16)' } : undefined}
                    >
                      {t}
                    </button>
                  )
                })}
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <label className="flex flex-col gap-1 text-xs">
                <span>Allowed Directories Sandbox (one per line, optional)</span>
                <textarea rows={2} className="ul-input font-mono-tech" value={draft.allowed_paths} onChange={(e) => setDraft({ ...draft, allowed_paths: e.target.value })} placeholder="E:\github-projects\Mark-LIV" />
              </label>
              <label className="flex flex-col gap-1 text-xs">
                <span>Blocked Command Patterns (one per line, optional)</span>
                <textarea rows={2} className="ul-input font-mono-tech" value={draft.blocked_commands} onChange={(e) => setDraft({ ...draft, blocked_commands: e.target.value })} placeholder="npm publish&#10;git push --force" />
              </label>
            </div>

            <label className="flex items-center gap-2 text-xs cursor-pointer">
              <input type="checkbox" checked={draft.enabled} onChange={(e) => setDraft({ ...draft, enabled: e.target.checked })} />
              Agent enabled for task dispatch & swarm supervisor
            </label>

            <div className="flex justify-end gap-2 pt-2" style={{ borderTop: '1px solid var(--border)' }}>
              <button type="button" onClick={() => setModalOpen(false)} className="ul-btn">Cancel</button>
              <button type="submit" className="ul-btn ul-btn-primary">{editingId ? 'Save changes' : 'Create agent'}</button>
            </div>
          </form>
        </div>
      )}

      {/* History Inspector Modal */}
      {historyAgent && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ background: 'rgba(0,0,0,0.68)' }} onClick={() => setHistoryAgent(null)}>
          <div className="w-full max-w-2xl max-h-[85vh] overflow-y-auto ul-card flex flex-col gap-3" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold">{historyAgent.name} — Task History</h2>
              <button onClick={() => setHistoryAgent(null)} className="cursor-pointer"><X size={18} /></button>
            </div>
            {historyAgent.history.length === 0 ? (
              <p className="text-sm py-6 text-center" style={{ color: 'var(--text-muted)' }}>No completed tasks yet.</p>
            ) : (
              [...historyAgent.history].reverse().map((h, i) => (
                <div key={i} className="ul-surface-2 rounded-lg p-3 flex flex-col gap-1.5">
                  <div className="flex items-center justify-between gap-2 text-xs">
                    <span className="font-semibold">{h.task}</span>
                    <span className="font-mono-tech" style={{ color: h.status === 'success' ? 'var(--success)' : 'var(--danger)' }}>
                      {h.status}
                    </span>
                  </div>
                  <p className="text-xs whitespace-pre-wrap" style={{ color: 'var(--text-muted)' }}>{h.result}</p>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  )
}
