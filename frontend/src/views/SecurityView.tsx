import { useEffect, useState } from 'react'
import { KeyRound, Lock, RefreshCw, ShieldCheck } from 'lucide-react'
import { api } from '../api'
import type { SecurityPolicy } from '../types'

export function SecurityView() {
  const [policy, setPolicy] = useState<SecurityPolicy | null>(null)
  const [vaultEncrypted, setVaultEncrypted] = useState(false)
  const [secrets, setSecrets] = useState<Record<string, { masked: string; source: string }>>({})
  const [pairedDevices, setPairedDevices] = useState(0)
  const [allowedPathsText, setAllowedPathsText] = useState('')
  const [blockedText, setBlockedText] = useState('')
  const [msg, setMsg] = useState('')

  const load = async () => {
    const res = await api.get<{
      policy: SecurityPolicy
      vault_encrypted: boolean
      secrets: Record<string, { masked: string; source: string }>
      paired_devices: number
    }>('/api/security')
    setPolicy(res.policy)
    setVaultEncrypted(res.vault_encrypted)
    setSecrets(res.secrets)
    setPairedDevices(res.paired_devices)
    setAllowedPathsText((res.policy.allowed_paths || []).join('\n'))
    setBlockedText((res.policy.blocked_command_patterns || []).join('\n'))
  }

  useEffect(() => { load().catch(() => {}) }, [])

  const save = async () => {
    if (!policy) return
    await api.put('/api/security', {
      ...policy,
      allowed_paths: allowedPathsText.split('\n').map((s) => s.trim()).filter(Boolean),
      blocked_command_patterns: blockedText.split('\n').map((s) => s.trim()).filter(Boolean),
    })
    setMsg('Security policy saved.')
    await load()
  }

  const rotate = async () => {
    const res = await api.post<{ ok: boolean; reencrypted_count?: number; error?: string }>('/api/security/rotate-vault')
    setMsg(res.ok ? `Vault master key rotated (${res.reencrypted_count} secrets re-encrypted).` : (res.error || 'Failed'))
    await load()
  }

  if (!policy) return null

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h1 className="text-lg font-semibold">Security, RBAC Sandbox & Secret Vault</h1>
        <p className="text-xs" style={{ color: 'var(--text-muted)' }}>
          Enforce directory boundaries, block dangerous shell commands, and protect API keys with local encryption.
        </p>
      </div>

      {msg && <div className="text-xs px-3 py-2 rounded-lg font-mono-tech" style={{ background: 'rgba(0,212,255,0.12)', color: 'var(--primary)' }}>{msg}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <section className="ul-card flex flex-col gap-3">
          <h2 className="text-sm font-semibold flex items-center gap-2">
            <ShieldCheck size={16} style={{ color: 'var(--primary)' }} /> Global Sandbox Policy
          </h2>
          <label className="flex items-center gap-2 text-xs cursor-pointer">
            <input type="checkbox" checked={policy.enforce_sandbox} onChange={(e) => setPolicy({ ...policy, enforce_sandbox: e.target.checked })} />
            Enforce directory sandbox & command denylist across all agents
          </label>
          <label className="flex items-center gap-2 text-xs cursor-pointer">
            <input type="checkbox" checked={policy.require_approval_for_risky} onChange={(e) => setPolicy({ ...policy, require_approval_for_risky: e.target.checked })} />
            Require human approval for risky tools
          </label>
          <label className="flex flex-col gap-1 text-xs">
            <span>Global Allowed Directories (empty = unrestricted workspace)</span>
            <textarea rows={3} className="ul-input font-mono-tech text-xs" value={allowedPathsText} onChange={(e) => setAllowedPathsText(e.target.value)} placeholder="E:\github-projects\Mark-LIV" />
          </label>
          <label className="flex flex-col gap-1 text-xs">
            <span>Blocked Shell Command Patterns (regex, one per line)</span>
            <textarea rows={5} className="ul-input font-mono-tech text-xs" value={blockedText} onChange={(e) => setBlockedText(e.target.value)} />
          </label>
          <button onClick={save} className="ul-btn ul-btn-primary self-start">Save security policy</button>
        </section>

        <section className="ul-card flex flex-col gap-3">
          <h2 className="text-sm font-semibold flex items-center gap-2">
            <Lock size={16} style={{ color: 'var(--success)' }} /> Encrypted Secret Vault
          </h2>
          <div className="ul-surface-2 rounded-lg p-3 text-xs flex items-center justify-between">
            <span>Encryption: <strong>{vaultEncrypted ? 'Fernet (AES-128-CBC + HMAC)' : 'Unavailable'}</strong></span>
            <button onClick={rotate} className="ul-btn text-xs py-1 px-2.5"><RefreshCw size={12} /> Rotate key</button>
          </div>
          <div className="flex flex-col gap-1.5">
            {Object.entries(secrets).length === 0 ? (
              <p className="text-xs" style={{ color: 'var(--text-dim)' }}>No API keys saved yet.</p>
            ) : (
              Object.entries(secrets).map(([k, v]) => (
                <div key={k} className="ul-surface-2 rounded px-3 py-2 flex items-center justify-between text-xs font-mono-tech">
                  <span className="flex items-center gap-2"><KeyRound size={12} style={{ color: 'var(--primary)' }} /> {k}</span>
                  <span style={{ color: 'var(--text-muted)' }}>{v.masked} ({v.source})</span>
                </div>
              ))
            )}
          </div>
          <div className="pt-3 mt-auto flex items-center justify-between text-xs" style={{ borderTop: '1px solid var(--border)' }}>
            <span>Paired phone remote sessions: <strong>{pairedDevices}</strong></span>
            <button
              onClick={async () => { await api.post('/api/security/revoke-devices').catch(() => {}); setMsg('All paired devices revoked.'); await load() }}
              className="ul-btn ul-btn-danger text-xs py-1 px-2.5"
            >
              Revoke sessions
            </button>
          </div>
        </section>
      </div>
    </div>
  )
}
