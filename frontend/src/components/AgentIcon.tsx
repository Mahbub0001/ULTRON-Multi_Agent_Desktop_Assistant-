import {
  Bot, Code2, Cpu, Database, FileText, Globe, Search, Shield, Sparkles, Terminal, Wrench, Zap,
} from 'lucide-react'

export const ICON_OPTIONS = [
  'bot', 'search', 'code', 'cpu', 'file-text', 'shield', 'globe', 'terminal', 'sparkles', 'database', 'wrench', 'zap',
] as const

export function AgentIcon({ name, color, size = 18 }: { name?: string; color?: string; size?: number }) {
  const props = { size, style: { color: color || 'var(--primary)' }, strokeWidth: 1.9 }
  switch (name) {
    case 'search': return <Search {...props} />
    case 'code': return <Code2 {...props} />
    case 'cpu': return <Cpu {...props} />
    case 'file-text': return <FileText {...props} />
    case 'shield': return <Shield {...props} />
    case 'globe': return <Globe {...props} />
    case 'terminal': return <Terminal {...props} />
    case 'sparkles': return <Sparkles {...props} />
    case 'database': return <Database {...props} />
    case 'wrench': return <Wrench {...props} />
    case 'zap': return <Zap {...props} />
    default: return <Bot {...props} />
  }
}

export function stateBadgeStyle(state: string): { color: string; bg: string; label: string } {
  switch (state) {
    case 'WORKING':
      return { color: '#00d4ff', bg: 'rgba(0,212,255,0.14)', label: 'Working' }
    case 'PAUSED':
      return { color: '#ffcc00', bg: 'rgba(255,204,0,0.14)', label: 'Paused' }
    case 'QUEUED':
      return { color: '#a78bfa', bg: 'rgba(167,139,250,0.14)', label: 'Queued' }
    case 'WAITING_APPROVAL':
      return { color: '#ff6b00', bg: 'rgba(255,107,0,0.16)', label: 'Needs approval' }
    case 'COMPLETED':
      return { color: '#00ff88', bg: 'rgba(0,255,136,0.14)', label: 'Completed' }
    case 'ERROR':
      return { color: '#ff3355', bg: 'rgba(255,51,85,0.14)', label: 'Error' }
    case 'CANCELLED':
      return { color: '#94a3b8', bg: 'rgba(148,163,184,0.14)', label: 'Cancelled' }
    default:
      return { color: 'var(--text-muted)', bg: 'var(--surface-2)', label: 'Idle' }
  }
}
