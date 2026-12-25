import { useEffect, useMemo, useRef, useState } from 'react'
import { Command, Search } from 'lucide-react'
import type { NavView } from '../types'

interface PaletteAction {
  id: string
  label: string
  group: string
  shortcut?: string
  run: () => void
}

interface Props {
  open: boolean
  onClose: () => void
  onNavigate: (v: NavView) => void
  onToggleTheme: () => void
  onToggleMute: () => void
  onOpenNewAgent: () => void
  onToggleDemoSpeak: () => void
}

export function CommandPalette({
  open, onClose, onNavigate, onToggleTheme, onToggleMute, onOpenNewAgent, onToggleDemoSpeak,
}: Props) {
  const [query, setQuery] = useState('')
  const [idx, setIdx] = useState(0)
  const inputRef = useRef<HTMLInputElement | null>(null)

  const actions = useMemo<PaletteAction[]>(() => [
    { id: 'nav-cmd', label: 'Go to Command Center', group: 'Navigate', run: () => onNavigate('command') },
    { id: 'nav-agents', label: 'Go to Custom Agents', group: 'Navigate', run: () => onNavigate('agents') },
    { id: 'nav-wf', label: 'Go to Workflows & Templates', group: 'Navigate', run: () => onNavigate('workflows') },
    { id: 'nav-prov', label: 'Go to Providers & API Keys (FreeLLMAPI)', group: 'Navigate', run: () => onNavigate('providers') },
    { id: 'nav-app', label: 'Go to Approval Queue & Undo', group: 'Navigate', run: () => onNavigate('approvals') },
    { id: 'nav-audit', label: 'Go to Observability & Audit Logs', group: 'Navigate', run: () => onNavigate('audit') },
    { id: 'nav-plugins', label: 'Go to Plugins Marketplace', group: 'Navigate', run: () => onNavigate('plugins') },
    { id: 'nav-sec', label: 'Go to Security & Secret Vault', group: 'Navigate', run: () => onNavigate('security') },
    { id: 'nav-set', label: 'Go to Settings & Customization', group: 'Navigate', run: () => onNavigate('settings') },
    { id: 'act-new-agent', label: 'Create new custom agent', group: 'Action', run: () => { onNavigate('agents'); onOpenNewAgent() } },
    { id: 'act-mute', label: 'Toggle microphone mute', group: 'Action', run: onToggleMute },
    { id: 'act-speak', label: 'Toggle face speech preview', group: 'Action', run: onToggleDemoSpeak },
    { id: 'act-theme', label: 'Cycle workspace theme (Dark / Light)', group: 'Action', run: onToggleTheme },
  ], [onNavigate, onOpenNewAgent, onToggleDemoSpeak, onToggleMute, onToggleTheme])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    return q ? actions.filter((a) => `${a.group} ${a.label}`.toLowerCase().includes(q)) : actions
  }, [actions, query])

  useEffect(() => {
    if (open) {
      setQuery('')
      setIdx(0)
      setTimeout(() => inputRef.current?.focus(), 10)
    }
  }, [open])

  if (!open) return null

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center pt-24 px-4"
      style={{ background: 'rgba(0,0,0,0.62)', backdropFilter: 'blur(4px)' }}
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Command palette"
    >
      <div
        className="w-full max-w-lg rounded-xl overflow-hidden shadow-2xl"
        style={{ background: 'var(--surface)', border: '1px solid var(--border-strong)' }}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2 px-3.5 py-2.5" style={{ borderBottom: '1px solid var(--border)' }}>
          <Search size={16} style={{ color: 'var(--text-muted)' }} />
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => { setQuery(e.target.value); setIdx(0) }}
            onKeyDown={(e) => {
              if (e.key === 'Escape') onClose()
              else if (e.key === 'ArrowDown') { e.preventDefault(); setIdx((i) => Math.min(filtered.length - 1, i + 1)) }
              else if (e.key === 'ArrowUp') { e.preventDefault(); setIdx((i) => Math.max(0, i - 1)) }
              else if (e.key === 'Enter' && filtered[idx]) { filtered[idx].run(); onClose() }
            }}
            placeholder="Jump to a view or run an action..."
            className="flex-1 bg-transparent text-sm outline-none"
            style={{ color: 'var(--text)' }}
          />
          <kbd className="font-mono-tech text-[11px] px-1.5 py-0.5 rounded" style={{ background: 'var(--surface-2)', color: 'var(--text-muted)', border: '1px solid var(--border)' }}>
            ESC
          </kbd>
        </div>
        <div className="max-h-80 overflow-y-auto p-1.5">
          {filtered.length === 0 ? (
            <div className="py-8 text-center text-sm" style={{ color: 'var(--text-muted)' }}>No matching commands.</div>
          ) : (
            filtered.map((item, i) => (
              <button
                key={item.id}
                onClick={() => { item.run(); onClose() }}
                onMouseEnter={() => setIdx(i)}
                className="w-full flex items-center justify-between px-3 py-2 rounded-lg text-left text-sm cursor-pointer"
                style={{
                  background: i === idx ? 'var(--surface-hover)' : 'transparent',
                  color: 'var(--text)',
                }}
              >
                <span className="flex items-center gap-2.5">
                  <Command size={13} style={{ color: i === idx ? 'var(--primary)' : 'var(--text-dim)' }} />
                  {item.label}
                </span>
                <span className="text-xs" style={{ color: 'var(--text-dim)' }}>{item.group}</span>
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  )
}
