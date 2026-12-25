import { useCallback, useEffect, useState } from 'react'
import { Download, RefreshCw, Search, Trash2 } from 'lucide-react'
import { api } from '../api'
import type { AuditEvent, AuditStats } from '../types'

export function AuditView() {
  const [events, setEvents] = useState<AuditEvent[]>([])
  const [stats, setStats] = useState<AuditStats | null>(null)
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('')
  const [status, setStatus] = useState('')

  const load = useCallback(async () => {
    const qs = new URLSearchParams({ limit: '250' })
    if (search.trim()) qs.set('search', search.trim())
    if (category) qs.set('category', category)
    if (status) qs.set('status', status)
    const res = await api.get<{ events: AuditEvent[]; stats: AuditStats }>(`/api/audit?${qs.toString()}`)
    setEvents(res.events)
    setStats(res.stats)
  }, [search, category, status])

  useEffect(() => {
    load().catch(() => {})
  }, [load])

  const exportFile = (format: 'json' | 'csv') => {
    const qs = new URLSearchParams({ format })
    if (search.trim()) qs.set('search', search.trim())
    if (category) qs.set('category', category)
    if (status) qs.set('status', status)
    window.open(`/api/audit/export?${qs.toString()}`, '_blank')
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-semibold">Observability & Audit Logs</h1>
          <p className="text-xs" style={{ color: 'var(--text-muted)' }}>
            Structured timeline of every agent step, tool call, LLM request, latency, token count, and security block.
          </p>
        </div>
        <div className="flex gap-2">
          <button onClick={() => exportFile('csv')} className="ul-btn text-xs"><Download size={13} /> CSV</button>
          <button onClick={() => exportFile('json')} className="ul-btn text-xs"><Download size={13} /> JSON</button>
          <button onClick={() => load()} className="ul-btn text-xs"><RefreshCw size={13} /> Refresh</button>
          <button
            onClick={async () => { if (confirm('Clear all audit log entries?')) { await api.del('/api/audit'); await load() } }}
            className="ul-btn ul-btn-danger text-xs"
          >
            <Trash2 size={13} /> Clear
          </button>
        </div>
      </div>

      {stats && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <div className="ul-card">
            <div className="text-xs" style={{ color: 'var(--text-muted)' }}>Total Events</div>
            <div className="font-mono-tech text-xl font-semibold mt-1">{stats.total_events}</div>
            <div className="text-[11px]" style={{ color: 'var(--text-dim)' }}>{stats.blocked_count} blocked</div>
          </div>
          <div className="ul-card">
            <div className="text-xs" style={{ color: 'var(--text-muted)' }}>Error Rate</div>
            <div className="font-mono-tech text-xl font-semibold mt-1" style={{ color: stats.error_rate > 5 ? 'var(--danger)' : 'var(--success)' }}>
              {stats.error_rate}%
            </div>
            <div className="text-[11px]" style={{ color: 'var(--text-dim)' }}>{stats.error_count} errors</div>
          </div>
          <div className="ul-card">
            <div className="text-xs" style={{ color: 'var(--text-muted)' }}>Avg Latency</div>
            <div className="font-mono-tech text-xl font-semibold mt-1">{stats.avg_latency_ms} ms</div>
          </div>
          <div className="ul-card">
            <div className="text-xs" style={{ color: 'var(--text-muted)' }}>Total Tokens</div>
            <div className="font-mono-tech text-xl font-semibold mt-1">{stats.total_tokens.toLocaleString()}</div>
            <div className="text-[11px] font-mono-tech" style={{ color: 'var(--text-dim)' }}>
              {stats.tokens_in} in / {stats.tokens_out} out
            </div>
          </div>
        </div>
      )}

      <div className="ul-card flex flex-col gap-3">
        <div className="flex flex-wrap gap-2">
          <div className="relative flex-1 min-w-[200px]">
            <Search size={14} className="absolute left-2.5 top-1/2 -translate-y-1/2" style={{ color: 'var(--text-dim)' }} />
            <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search actor, action, model, detail..." className="ul-input pl-8 text-xs" />
          </div>
          <select value={category} onChange={(e) => setCategory(e.target.value)} className="ul-input w-auto text-xs">
            <option value="">All categories</option>
            {['agent', 'tool', 'llm', 'security', 'approval', 'workflow', 'plugin', 'system'].map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
          <select value={status} onChange={(e) => setStatus(e.target.value)} className="ul-input w-auto text-xs">
            <option value="">All statuses</option>
            {['ok', 'warn', 'error', 'blocked'].map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr style={{ borderBottom: '1px solid var(--border)', color: 'var(--text-muted)' }}>
                <th className="py-2 pr-3 font-medium">Time</th>
                <th className="py-2 pr-3 font-medium">Category</th>
                <th className="py-2 pr-3 font-medium">Actor</th>
                <th className="py-2 pr-3 font-medium">Action</th>
                <th className="py-2 pr-3 font-medium">Provider / Model</th>
                <th className="py-2 pr-3 font-medium">Latency</th>
                <th className="py-2 pr-3 font-medium">Status</th>
                <th className="py-2 font-medium">Detail</th>
              </tr>
            </thead>
            <tbody className="font-mono-tech">
              {events.length === 0 ? (
                <tr><td colSpan={8} className="py-8 text-center font-sans" style={{ color: 'var(--text-dim)' }}>No events match the current filter.</td></tr>
              ) : (
                events.map((ev) => (
                  <tr key={ev.id} style={{ borderBottom: '1px solid var(--border)' }}>
                    <td className="py-2 pr-3 whitespace-nowrap" style={{ color: 'var(--text-dim)' }}>
                      {new Date(ev.timestamp * 1000).toLocaleTimeString([], { hour12: false })}
                    </td>
                    <td className="py-2 pr-3">{ev.category}</td>
                    <td className="py-2 pr-3">{ev.actor}</td>
                    <td className="py-2 pr-3">{ev.action}</td>
                    <td className="py-2 pr-3" style={{ color: 'var(--text-muted)' }}>
                      {ev.provider ? `${ev.provider}${ev.model ? `/${ev.model}` : ''}` : '—'}
                    </td>
                    <td className="py-2 pr-3">{ev.latency_ms ? `${ev.latency_ms}ms` : '—'}</td>
                    <td className="py-2 pr-3">
                      <span
                        className="px-1.5 py-0.5 rounded text-[10px]"
                        style={{
                          color: ev.status === 'ok' ? 'var(--success)' : ev.status === 'warn' ? 'var(--warning)' : 'var(--danger)',
                          background: ev.status === 'ok' ? 'rgba(0,255,136,0.12)' : ev.status === 'warn' ? 'rgba(255,204,0,0.12)' : 'rgba(255,51,85,0.12)',
                        }}
                      >
                        {ev.status}
                      </span>
                    </td>
                    <td className="py-2 max-w-xs truncate" title={ev.detail} style={{ color: 'var(--text-muted)' }}>
                      {ev.detail || '—'}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
