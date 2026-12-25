import { useEffect, useState } from 'react'
import { Play, Plus, Square, Trash2, X } from 'lucide-react'
import { api } from '../api'
import { stateBadgeStyle } from '../components/AgentIcon'
import type { AgentRecord, WorkflowRun, WorkflowStep, WorkflowTemplate } from '../types'

interface Props {
  agents: AgentRecord[]
  runsOverride?: WorkflowRun[]
}

export function WorkflowsView({ agents }: Props) {
  const [templates, setTemplates] = useState<WorkflowTemplate[]>([])
  const [runs, setRuns] = useState<WorkflowRun[]>([])
  const [inputs, setInputs] = useState<Record<string, string>>({})
  const [builderOpen, setBuilderOpen] = useState(false)
  const [name, setName] = useState('')
  const [desc, setDesc] = useState('')
  const [steps, setSteps] = useState<WorkflowStep[]>([
    { id: 'step_1', name: 'Step 1', agent_id: agents[0]?.id || 'alice', prompt_template: '{{input}}', depends_on: [] },
  ])

  const load = async () => {
    const res = await api.get<{ workflows: WorkflowTemplate[]; runs: WorkflowRun[] }>('/api/workflows')
    setTemplates(res.workflows)
    setRuns(res.runs)
  }

  useEffect(() => {
    load().catch(() => {})
    const id = setInterval(() => load().catch(() => {}), 3500)
    return () => clearInterval(id)
  }, [])

  const runTpl = async (wfId: string) => {
    const input = (inputs[wfId] || '').trim()
    if (!input) return
    await api.post(`/api/workflows/${wfId}/run`, { input })
    setInputs((p) => ({ ...p, [wfId]: '' }))
    await load()
  }

  const saveTemplate = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!name.trim() || steps.length === 0) return
    await api.post('/api/workflows', { name: name.trim(), description: desc.trim(), category: 'Custom', steps })
    setBuilderOpen(false)
    setName('')
    setDesc('')
    setSteps([{ id: 'step_1', name: 'Step 1', agent_id: agents[0]?.id || 'alice', prompt_template: '{{input}}', depends_on: [] }])
    await load()
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-semibold">Workflows & Automation Templates</h1>
          <p className="text-xs" style={{ color: 'var(--text-muted)' }}>
            Chain agents in sequence or parallel DAG stages using <code>{'{{input}}'}</code> and <code>{'{{prev.step_id}}'}</code>.
          </p>
        </div>
        <button onClick={() => setBuilderOpen(true)} className="ul-btn ul-btn-primary">
          <Plus size={14} /> New template
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {templates.map((wf) => (
          <div key={wf.id} className="ul-card flex flex-col gap-3">
            <div className="flex items-start justify-between gap-2">
              <div>
                <span className="text-[11px] font-mono-tech px-2 py-0.5 rounded ul-surface-2" style={{ color: 'var(--primary)' }}>{wf.category}</span>
                <h2 className="text-sm font-semibold mt-1.5">{wf.name}</h2>
                <p className="text-xs mt-1" style={{ color: 'var(--text-muted)' }}>{wf.description}</p>
              </div>
              <button
                onClick={async () => { await api.del(`/api/workflows/${wf.id}`); await load() }}
                className="ul-btn ul-btn-danger py-1 px-2"
                title="Delete template"
              >
                <Trash2 size={12} />
              </button>
            </div>
            <div className="flex flex-col gap-1.5">
              {wf.steps.map((s) => (
                <div key={s.id} className="ul-surface-2 rounded-md px-2.5 py-1.5 flex items-center justify-between text-xs">
                  <span className="font-medium truncate">{s.name}</span>
                  <span className="font-mono-tech text-[11px] shrink-0" style={{ color: 'var(--text-muted)' }}>
                    {s.agent_id}{s.depends_on.length ? ` ← ${s.depends_on.join(',')}` : ' (parallel)'}
                  </span>
                </div>
              ))}
            </div>
            <div className="flex gap-2 mt-auto">
              <input
                value={inputs[wf.id] || ''}
                onChange={(e) => setInputs((p) => ({ ...p, [wf.id]: e.target.value }))}
                placeholder="Workflow input goal..."
                className="ul-input flex-1 text-xs py-1.5"
              />
              <button onClick={() => runTpl(wf.id)} disabled={!(inputs[wf.id] || '').trim()} className="ul-btn ul-btn-primary text-xs py-1.5">
                <Play size={13} /> Run
              </button>
            </div>
          </div>
        ))}
      </div>

      {/* Recent Runs */}
      <section className="ul-card flex flex-col gap-3">
        <h2 className="text-sm font-semibold">Recent Workflow Runs ({runs.length})</h2>
        {runs.length === 0 ? (
          <p className="text-xs" style={{ color: 'var(--text-dim)' }}>No runs yet. Pick a template above to execute it in one click.</p>
        ) : (
          runs.map((r) => {
            const badge = stateBadgeStyle(r.status.toUpperCase())
            return (
              <div key={r.id} className="ul-surface-2 rounded-lg p-3 flex flex-col gap-2">
                <div className="flex items-center justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-sm font-semibold">{r.workflow_name}</div>
                    <div className="text-xs truncate" style={{ color: 'var(--text-muted)' }}>{r.input}</div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className="text-[11px] px-2 py-0.5 rounded-full" style={{ color: badge.color, background: badge.bg }}>{r.status}</span>
                    {r.status === 'running' && (
                      <button onClick={() => api.post(`/api/workflows/runs/${r.id}/cancel`).then(load)} className="ul-btn ul-btn-danger py-1 px-2 text-xs">
                        <Square size={12} /> Cancel
                      </button>
                    )}
                  </div>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
                  {Object.values(r.steps).map((st) => (
                    <div key={st.id} className="rounded p-2 text-xs" style={{ background: 'var(--bg)', border: '1px solid var(--border)' }}>
                      <div className="flex items-center justify-between gap-1 font-medium">
                        <span>{st.name}</span>
                        <span className="font-mono-tech text-[10px]" style={{ color: st.status === 'completed' ? 'var(--success)' : st.status === 'error' ? 'var(--danger)' : 'var(--primary)' }}>
                          {st.status}
                        </span>
                      </div>
                      {(st.output || st.error) && (
                        <p className="mt-1 text-[11px] line-clamp-3" style={{ color: 'var(--text-muted)' }}>{st.output || st.error}</p>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )
          })
        )}
      </section>

      {builderOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ background: 'rgba(0,0,0,0.68)' }}>
          <form onSubmit={saveTemplate} className="w-full max-w-2xl max-h-[90vh] overflow-y-auto ul-card flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold">Create Workflow Template</h2>
              <button type="button" onClick={() => setBuilderOpen(false)} className="cursor-pointer"><X size={18} /></button>
            </div>
            <input className="ul-input" placeholder="Template name" value={name} onChange={(e) => setName(e.target.value)} required />
            <input className="ul-input" placeholder="Description" value={desc} onChange={(e) => setDesc(e.target.value)} />
            <div className="flex flex-col gap-2">
              {steps.map((s, idx) => (
                <div key={idx} className="ul-surface-2 rounded-lg p-3 flex flex-col gap-2">
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                    <input className="ul-input text-xs" placeholder="Step ID" value={s.id} onChange={(e) => setSteps(steps.map((x, i) => i === idx ? { ...x, id: e.target.value } : x))} />
                    <input className="ul-input text-xs" placeholder="Step name" value={s.name} onChange={(e) => setSteps(steps.map((x, i) => i === idx ? { ...x, name: e.target.value } : x))} />
                    <select className="ul-input text-xs" value={s.agent_id} onChange={(e) => setSteps(steps.map((x, i) => i === idx ? { ...x, agent_id: e.target.value } : x))}>
                      {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
                    </select>
                  </div>
                  <textarea rows={2} className="ul-input text-xs font-mono-tech" placeholder="Prompt template using {{input}} or {{prev.step_1}}" value={s.prompt_template} onChange={(e) => setSteps(steps.map((x, i) => i === idx ? { ...x, prompt_template: e.target.value } : x))} />
                  {idx > 0 && (
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      <span style={{ color: 'var(--text-muted)' }}>Depends on:</span>
                      {steps.slice(0, idx).map((prev) => {
                        const checked = s.depends_on.includes(prev.id)
                        return (
                          <label key={prev.id} className="flex items-center gap-1 cursor-pointer">
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={() => setSteps(steps.map((x, i) => i === idx ? { ...x, depends_on: checked ? x.depends_on.filter((d) => d !== prev.id) : [...x.depends_on, prev.id] } : x))}
                            />
                            {prev.id}
                          </label>
                        )
                      })}
                    </div>
                  )}
                </div>
              ))}
              <button
                type="button"
                onClick={() => setSteps([...steps, { id: `step_${steps.length + 1}`, name: `Step ${steps.length + 1}`, agent_id: agents[0]?.id || 'alice', prompt_template: `{{prev.step_${steps.length}}}`, depends_on: [`step_${steps.length}`] }])}
                className="ul-btn text-xs self-start"
              >
                <Plus size={13} /> Add step
              </button>
            </div>
            <div className="flex justify-end gap-2 pt-2" style={{ borderTop: '1px solid var(--border)' }}>
              <button type="button" onClick={() => setBuilderOpen(false)} className="ul-btn">Cancel</button>
              <button type="submit" className="ul-btn ul-btn-primary">Save template</button>
            </div>
          </form>
        </div>
      )}
    </div>
  )
}
