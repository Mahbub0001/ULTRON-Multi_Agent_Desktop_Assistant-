import { useEffect, useState } from 'react'
import { CheckCircle2, ShieldAlert, Undo2, XCircle } from 'lucide-react'
import { api } from '../api'
import type { ApprovalItem } from '../types'

interface Props {
  approvals: ApprovalItem[]
  onRefresh: () => Promise<void>
}

export function ApprovalsView({ approvals, onRefresh }: Props) {
  const [undoStack, setUndoStack] = useState<Array<{ label: string }>>([])
  const [undoMsg, setUndoMsg] = useState('')

  const load = async () => {
    const res = await api.get<{ pending: ApprovalItem[]; undo_stack: Array<{ label: string }> }>('/api/approvals')
    setUndoStack(res.undo_stack || [])
  }

  useEffect(() => {
    load().catch(() => {})
  }, [approvals])

  const decide = async (id: string, accepted: boolean) => {
    await api.post(`/api/approvals/${id}/resolve`, { accepted })
    await onRefresh()
    await load()
  }

  const runUndo = async () => {
    const res = await api.post<{ ok: boolean; result?: string }>('/api/undo')
    setUndoMsg(res.result || 'Done.')
    await load()
  }

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h1 className="text-lg font-semibold">Approval Center & Undo Stack</h1>
        <p className="text-xs" style={{ color: 'var(--text-muted)' }}>
          Human-in-the-loop gate for irreversible actions. Models cannot bypass or forge approval tokens.
        </p>
      </div>

      <section className="ul-card flex flex-col gap-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold flex items-center gap-2">
            <ShieldAlert size={16} style={{ color: 'var(--accent)' }} /> Pending Approvals ({approvals.length})
          </h2>
        </div>
        {approvals.length === 0 ? (
          <div className="py-8 text-center text-sm" style={{ color: 'var(--text-dim)' }}>
            All clear. No risky actions waiting for your decision.
          </div>
        ) : (
          approvals.map((item) => (
            <div key={item.id} className="ul-surface-2 rounded-lg p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-mono-tech px-2 py-0.5 rounded" style={{ background: 'rgba(255,107,0,0.16)', color: 'var(--accent)' }}>
                    {item.risk_level.toUpperCase()}
                  </span>
                  <span className="text-xs" style={{ color: 'var(--text-muted)' }}>Agent: {item.agent_name}</span>
                </div>
                <div className="text-sm font-semibold mt-1">{item.title}</div>
                <p className="text-xs mt-0.5 break-words" style={{ color: 'var(--text-muted)' }}>{item.detail}</p>
              </div>
              <div className="flex gap-2 shrink-0">
                <button onClick={() => decide(item.id, false)} className="ul-btn ul-btn-danger">
                  <XCircle size={14} /> Reject
                </button>
                <button onClick={() => decide(item.id, true)} className="ul-btn ul-btn-primary">
                  <CheckCircle2 size={14} /> Approve
                </button>
              </div>
            </div>
          ))
        )}
      </section>

      <section className="ul-card flex flex-col gap-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold flex items-center gap-2">
            <Undo2 size={16} style={{ color: 'var(--primary)' }} /> Recent Reversible Actions
          </h2>
          <button onClick={runUndo} className="ul-btn text-xs">
            <Undo2 size={13} /> Undo last action
          </button>
        </div>
        {undoMsg && <p className="text-xs font-mono-tech" style={{ color: 'var(--primary)' }}>{undoMsg}</p>}
        {undoStack.length === 0 ? (
          <p className="text-xs" style={{ color: 'var(--text-dim)' }}>No reversible actions recorded in this session yet.</p>
        ) : (
          <div className="flex flex-col gap-1.5">
            {undoStack.slice().reverse().map((u, i) => (
              <div key={i} className="ul-surface-2 rounded px-3 py-2 text-xs font-mono-tech">{u.label}</div>
            ))}
          </div>
        )}
      </section>
    </div>
  )
}
