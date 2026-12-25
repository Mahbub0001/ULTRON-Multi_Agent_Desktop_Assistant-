import { useState } from 'react'
import { Check, KeyRound, Plus, RefreshCw, ShieldCheck, Trash2, X, Zap } from 'lucide-react'
import { api } from '../api'
import type { ProviderRecord, ProvidersState } from '../types'

interface Props {
  state: ProvidersState
  onRefresh: () => Promise<void>
}

export function ProvidersView({ state, onRefresh }: Props) {
  const [keyDrafts, setKeyDrafts] = useState<Record<string, string>>({})
  const [testResults, setTestResults] = useState<Record<string, { ok: boolean; msg: string }>>({})
  const [testingId, setTestingId] = useState<string | null>(null)
  const [modalOpen, setModalOpen] = useState(false)
  const [draft, setDraft] = useState({
    id: '', name: '', kind: 'openai' as ProviderRecord['kind'],
    base_url: 'http://localhost:3001/v1', default_model: 'auto', api_key: '', requires_key: true,
  })

  const saveKey = async (pid: string) => {
    const val = (keyDrafts[pid] || '').trim()
    await api.put(`/api/providers/${pid}/key`, { api_key: val })
    setKeyDrafts((p) => ({ ...p, [pid]: '' }))
    await onRefresh()
  }

  const setActive = async (pid: string) => {
    await api.put('/api/providers/routing', { active_provider: pid, fallback_chain: state.fallback_chain })
    await onRefresh()
  }

  const toggleFallback = async (pid: string) => {
    const exists = state.fallback_chain.includes(pid)
    const next = exists ? state.fallback_chain.filter((x) => x !== pid) : [...state.fallback_chain, pid]
    await api.put('/api/providers/routing', { active_provider: state.active_provider, fallback_chain: next })
    await onRefresh()
  }

  const testConn = async (pid: string) => {
    setTestingId(pid)
    try {
      const res = await api.post<{ ok: boolean; latency_ms?: number; error?: string }>(`/api/providers/${pid}/test`)
      setTestResults((p) => ({
        ...p,
        [pid]: res.ok ? { ok: true, msg: `Connected (${res.latency_ms} ms)` } : { ok: false, msg: res.error || 'Failed' },
      }))
    } finally {
      setTestingId(null)
    }
  }

  const updateField = async (p: ProviderRecord, patch: Partial<ProviderRecord>) => {
    await api.post('/api/providers', { ...p, ...patch })
    await onRefresh()
  }

  const fetchModels = async (pid: string) => {
    const res = await api.get<{ ok: boolean; models: string[]; error?: string }>(`/api/providers/${pid}/models`)
    setTestResults((p) => ({
      ...p,
      [pid]: res.ok ? { ok: true, msg: `Found ${res.models.length} model(s)` } : { ok: false, msg: res.error || 'Could not fetch models' },
    }))
    if (res.ok && res.models.length) {
      const prov = state.providers.find((x) => x.id === pid)
      if (prov) await updateField(prov, { models: res.models })
    }
  }

  const addCustom = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!draft.name.trim()) return
    const id = (draft.id || draft.name).toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '')
    await api.post('/api/providers', { ...draft, id, models: [draft.default_model || 'auto'], enabled: true })
    setModalOpen(false)
    setDraft({ id: '', name: '', kind: 'openai', base_url: 'http://localhost:3001/v1', default_model: 'auto', api_key: '', requires_key: true })
    await onRefresh()
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold">Providers & API Key Vault</h1>
          <p className="text-xs flex items-center gap-1.5 mt-0.5" style={{ color: 'var(--text-muted)' }}>
            <ShieldCheck size={14} style={{ color: state.vault_encrypted ? 'var(--success)' : 'var(--warning)' }} />
            {state.vault_encrypted ? 'Fernet-encrypted local vault active — raw keys never leave the backend.' : 'Install cryptography to encrypt keys at rest.'}
          </p>
        </div>
        <button onClick={() => setModalOpen(true)} className="ul-btn ul-btn-primary">
          <Plus size={14} /> Add custom provider
        </button>
      </div>

      {/* Routing summary */}
      <div className="ul-card flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-xs">
          <span style={{ color: 'var(--text-muted)' }}>Primary active:</span>
          <span className="font-mono-tech font-semibold px-2.5 py-1 rounded" style={{ background: 'rgba(0,212,255,0.16)', color: 'var(--primary)' }}>
            {state.active_provider}
          </span>
        </div>
        <div className="text-xs flex flex-wrap items-center gap-1.5">
          <span style={{ color: 'var(--text-muted)' }}>Fallback chain:</span>
          {state.fallback_chain.length === 0 ? (
            <span style={{ color: 'var(--text-dim)' }}>None</span>
          ) : (
            state.fallback_chain.map((id) => (
              <span key={id} className="font-mono-tech px-2 py-0.5 rounded ul-surface-2">{id}</span>
            ))
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {state.providers.map((p) => {
          const isActive = state.active_provider === p.id
          const inFallback = state.fallback_chain.includes(p.id)
          const tr = testResults[p.id]
          const isFreeLlm = p.id === 'freellmapi'
          return (
            <article key={p.id} className="ul-card flex flex-col gap-3" style={{ borderColor: isActive ? 'var(--primary)' : undefined }}>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <h2 className="text-sm font-semibold">{p.name}</h2>
                    {isActive && <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full" style={{ background: 'var(--primary)', color: 'var(--primary-fg)' }}>ACTIVE</span>}
                    {isFreeLlm && <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full" style={{ background: 'rgba(0,255,136,0.16)', color: 'var(--success)' }}>FREE ROUTER</span>}
                    {p.cooling_down && <span className="text-[10px] px-2 py-0.5 rounded-full" style={{ background: 'rgba(255,204,0,0.16)', color: 'var(--warning)' }}>429 cooldown</span>}
                  </div>
                  <p className="text-xs mt-0.5" style={{ color: 'var(--text-muted)' }}>{p.description}</p>
                </div>
                <label className="flex items-center gap-1.5 text-xs cursor-pointer shrink-0">
                  <input type="checkbox" checked={p.enabled} onChange={(e) => updateField(p, { enabled: e.target.checked })} />
                  On
                </label>
              </div>

              {/* FreeLLMAPI quick endpoint presets */}
              {isFreeLlm && (
                <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                  <span style={{ color: 'var(--text-dim)' }}>Preset:</span>
                  <button
                    type="button"
                    onClick={() => updateField(p, { base_url: 'http://localhost:3001/v1' })}
                    className="ul-btn py-0.5 px-2 text-[11px] font-mono-tech"
                  >
                    Server :3001/v1
                  </button>
                  <button
                    type="button"
                    onClick={() => updateField(p, { base_url: 'http://127.0.0.1:31415/v1' })}
                    className="ul-btn py-0.5 px-2 text-[11px] font-mono-tech"
                  >
                    Desktop :31415/v1
                  </button>
                  {['auto', 'auto:fast', 'auto:smart', 'auto:reliable'].map((m) => (
                    <button
                      type="button"
                      key={m}
                      onClick={() => updateField(p, { default_model: m })}
                      className="ul-btn py-0.5 px-2 text-[11px] font-mono-tech"
                      style={p.default_model === m ? { borderColor: 'var(--primary)', color: 'var(--primary)' } : undefined}
                    >
                      {m}
                    </button>
                  ))}
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                <label className="flex flex-col gap-1">
                  <span style={{ color: 'var(--text-muted)' }}>Base URL</span>
                  <input
                    className="ul-input font-mono-tech text-xs py-1.5"
                    defaultValue={p.base_url}
                    onBlur={(e) => { if (e.target.value.trim() !== p.base_url) updateField(p, { base_url: e.target.value.trim() }) }}
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span style={{ color: 'var(--text-muted)' }}>Default Model</span>
                  <input
                    className="ul-input font-mono-tech text-xs py-1.5"
                    defaultValue={p.default_model}
                    list={`models-${p.id}`}
                    onBlur={(e) => { if (e.target.value.trim() !== p.default_model) updateField(p, { default_model: e.target.value.trim() }) }}
                  />
                  <datalist id={`models-${p.id}`}>
                    {p.models.map((m) => <option key={m} value={m} />)}
                  </datalist>
                </label>
              </div>

              {p.requires_key && (
                <div className="flex gap-2 items-center">
                  <div className="relative flex-1">
                    <KeyRound size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2" style={{ color: 'var(--text-dim)' }} />
                    <input
                      type="password"
                      value={keyDrafts[p.id] || ''}
                      onChange={(e) => setKeyDrafts((prev) => ({ ...prev, [p.id]: e.target.value }))}
                      placeholder={p.has_key ? `Saved: ${p.masked_key} (paste new key to replace)` : 'Paste API key...'}
                      className="ul-input pl-8 font-mono-tech text-xs py-1.5"
                    />
                  </div>
                  <button onClick={() => saveKey(p.id)} disabled={!(keyDrafts[p.id] || '').trim()} className="ul-btn ul-btn-primary text-xs py-1.5">
                    Save key
                  </button>
                </div>
              )}

              {tr && (
                <div className="text-xs font-mono-tech px-2.5 py-1.5 rounded" style={{ background: tr.ok ? 'rgba(0,255,136,0.12)' : 'rgba(255,51,85,0.12)', color: tr.ok ? 'var(--success)' : 'var(--danger)' }}>
                  {tr.msg}
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-2 pt-2" style={{ borderTop: '1px solid var(--border)' }}>
                <div className="flex gap-1.5">
                  <button onClick={() => testConn(p.id)} disabled={testingId === p.id} className="ul-btn text-xs py-1 px-2.5">
                    <Zap size={12} /> {testingId === p.id ? 'Testing...' : 'Test'}
                  </button>
                  <button onClick={() => fetchModels(p.id)} className="ul-btn text-xs py-1 px-2.5">
                    <RefreshCw size={12} /> Models
                  </button>
                </div>
                <div className="flex gap-1.5">
                  <button onClick={() => toggleFallback(p.id)} className="ul-btn text-xs py-1 px-2.5" style={inFallback ? { borderColor: 'var(--success)', color: 'var(--success)' } : undefined}>
                    {inFallback ? <Check size={12} /> : null} Fallback
                  </button>
                  {!isActive && (
                    <button onClick={() => setActive(p.id)} className="ul-btn ul-btn-primary text-xs py-1 px-2.5">
                      Set active
                    </button>
                  )}
                  {!['gemini', 'freellmapi', 'openai', 'openrouter', 'groq', 'anthropic', 'ollama'].includes(p.id) && (
                    <button onClick={async () => { await api.del(`/api/providers/${p.id}`); await onRefresh() }} className="ul-btn ul-btn-danger text-xs py-1 px-2">
                      <Trash2 size={12} />
                    </button>
                  )}
                </div>
              </div>
            </article>
          )
        })}
      </div>

      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ background: 'rgba(0,0,0,0.68)' }}>
          <form onSubmit={addCustom} className="w-full max-w-md ul-card flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold">Add Custom OpenAI-Compatible Provider</h2>
              <button type="button" onClick={() => setModalOpen(false)} className="cursor-pointer"><X size={18} /></button>
            </div>
            <input className="ul-input" placeholder="Display name (e.g. LM Studio, Cerebras)" value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} required />
            <select className="ul-input" value={draft.kind} onChange={(e) => setDraft({ ...draft, kind: e.target.value as ProviderRecord['kind'] })}>
              <option value="openai">OpenAI-compatible / FreeLLMAPI / LM Studio</option>
              <option value="ollama">Ollama Native</option>
              <option value="anthropic">Anthropic Messages</option>
              <option value="gemini">Google Gemini</option>
            </select>
            <input className="ul-input font-mono-tech" placeholder="Base URL (e.g. http://localhost:1234/v1)" value={draft.base_url} onChange={(e) => setDraft({ ...draft, base_url: e.target.value })} required />
            <input className="ul-input font-mono-tech" placeholder="Default model ID" value={draft.default_model} onChange={(e) => setDraft({ ...draft, default_model: e.target.value })} required />
            <label className="flex items-center gap-2 text-xs cursor-pointer">
              <input type="checkbox" checked={draft.requires_key} onChange={(e) => setDraft({ ...draft, requires_key: e.target.checked })} />
              Requires API key
            </label>
            {draft.requires_key && (
              <input type="password" className="ul-input font-mono-tech" placeholder="API key (encrypted in vault)" value={draft.api_key} onChange={(e) => setDraft({ ...draft, api_key: e.target.value })} />
            )}
            <div className="flex justify-end gap-2 pt-2" style={{ borderTop: '1px solid var(--border)' }}>
              <button type="button" onClick={() => setModalOpen(false)} className="ul-btn">Cancel</button>
              <button type="submit" className="ul-btn ul-btn-primary">Save provider</button>
            </div>
          </form>
        </div>
      )}
    </div>
  )
}
