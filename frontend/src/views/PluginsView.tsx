import { useEffect, useState } from 'react'
import { Plus, Puzzle, Settings2, Trash2, X } from 'lucide-react'
import { api } from '../api'
import type { PluginRecord } from '../types'

const STARTER_PLUGIN = `PLUGIN = {
    "name": "my_custom_tool",
    "description": "Describe what this tool does for ULTRON.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "query": {"type": "STRING", "description": "Input text"},
        },
        "required": ["query"],
    },
}

def run(parameters: dict) -> str:
    q = str(parameters.get("query", "")).strip()
    return f"Custom plugin received: {q}"
`

export function PluginsView() {
  const [plugins, setPlugins] = useState<PluginRecord[]>([])
  const [search, setSearch] = useState('')
  const [installOpen, setInstallOpen] = useState(false)
  const [filename, setFilename] = useState('my_custom_tool.py')
  const [code, setCode] = useState(STARTER_PLUGIN)
  const [installErr, setInstallErr] = useState('')
  const [configTarget, setConfigTarget] = useState<PluginRecord | null>(null)
  const [configVals, setConfigVals] = useState<Record<string, unknown>>({})

  const load = async () => {
    const res = await api.get<{ plugins: PluginRecord[] }>('/api/plugins')
    setPlugins(res.plugins)
  }

  useEffect(() => { load().catch(() => {}) }, [])

  const filtered = plugins.filter((p) => `${p.name} ${p.description} ${p.file}`.toLowerCase().includes(search.toLowerCase()))

  const toggle = async (p: PluginRecord) => {
    await api.post(`/api/plugins/${p.name}/toggle`, { enabled: !p.enabled })
    await load()
  }

  const install = async (e: React.FormEvent) => {
    e.preventDefault()
    setInstallErr('')
    try {
      const res = await api.post<{ ok: boolean; plugins: PluginRecord[] }>('/api/plugins/install', { filename, code })
      setPlugins(res.plugins)
      setInstallOpen(false)
    } catch (err) {
      setInstallErr((err as Error).message)
    }
  }

  const saveConfig = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!configTarget?.settings_schema) return
    await api.put(`/api/plugins/${configTarget.settings_schema.namespace}/config`, { values: configVals })
    setConfigTarget(null)
    await load()
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-semibold">Plugins & Skills Marketplace</h1>
          <p className="text-xs" style={{ color: 'var(--text-muted)' }}>
            Enable, disable, configure, or install drop-in Python plugins without editing core code.
          </p>
        </div>
        <button onClick={() => setInstallOpen(true)} className="ul-btn ul-btn-primary">
          <Plus size={14} /> Install plugin
        </button>
      </div>

      <input className="ul-input max-w-sm" placeholder="Filter plugins..." value={search} onChange={(e) => setSearch(e.target.value)} />

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {filtered.map((p) => (
          <article key={`${p.file}-${p.name}`} className="ul-card flex flex-col gap-3">
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-2 min-w-0">
                <Puzzle size={17} style={{ color: p.valid ? 'var(--primary)' : 'var(--danger)' }} />
                <div className="min-w-0">
                  <div className="text-sm font-semibold truncate">{p.name}</div>
                  <div className="font-mono-tech text-[11px]" style={{ color: 'var(--text-dim)' }}>{p.file}</div>
                </div>
              </div>
              {p.valid && (
                <label className="flex items-center gap-1.5 text-xs cursor-pointer shrink-0">
                  <input type="checkbox" checked={p.enabled} onChange={() => toggle(p)} />
                  {p.enabled ? 'On' : 'Off'}
                </label>
              )}
            </div>
            <p className="text-xs flex-1" style={{ color: p.valid ? 'var(--text-muted)' : 'var(--danger)' }}>
              {p.valid ? p.description : p.error}
            </p>
            <div className="flex justify-end gap-1.5 pt-2" style={{ borderTop: '1px solid var(--border)' }}>
              {p.settings_schema && (
                <button
                  onClick={() => { setConfigTarget(p); setConfigVals({ ...(p.settings_schema?.values || {}) }) }}
                  className="ul-btn text-xs py-1 px-2.5"
                >
                  <Settings2 size={12} /> Configure
                </button>
              )}
              <button
                onClick={async () => {
                  if (confirm(`Remove plugin file '${p.file}'?`)) {
                    const res = await api.del<{ plugins: PluginRecord[] }>(`/api/plugins/${p.file}`)
                    setPlugins(res.plugins)
                  }
                }}
                className="ul-btn ul-btn-danger text-xs py-1 px-2"
              >
                <Trash2 size={12} />
              </button>
            </div>
          </article>
        ))}
      </div>

      {installOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ background: 'rgba(0,0,0,0.68)' }}>
          <form onSubmit={install} className="w-full max-w-2xl ul-card flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold">Install Python Plugin</h2>
              <button type="button" onClick={() => setInstallOpen(false)} className="cursor-pointer"><X size={18} /></button>
            </div>
            {installErr && <div className="text-xs p-2 rounded" style={{ background: 'rgba(255,51,85,0.14)', color: 'var(--danger)' }}>{installErr}</div>}
            <input className="ul-input font-mono-tech text-xs" value={filename} onChange={(e) => setFilename(e.target.value)} placeholder="plugin_name.py" required />
            <textarea rows={14} className="ul-input font-mono-tech text-xs" value={code} onChange={(e) => setCode(e.target.value)} required />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setInstallOpen(false)} className="ul-btn">Cancel</button>
              <button type="submit" className="ul-btn ul-btn-primary">Validate & install</button>
            </div>
          </form>
        </div>
      )}

      {configTarget?.settings_schema && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ background: 'rgba(0,0,0,0.68)' }}>
          <form onSubmit={saveConfig} className="w-full max-w-md ul-card flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold">{configTarget.settings_schema.title}</h2>
              <button type="button" onClick={() => setConfigTarget(null)} className="cursor-pointer"><X size={18} /></button>
            </div>
            {configTarget.settings_schema.fields.map((f) => (
              <label key={f.key} className="flex flex-col gap-1 text-xs">
                <span>{f.label || f.key}</span>
                <input
                  type={f.secret ? 'password' : 'text'}
                  className="ul-input font-mono-tech"
                  value={String(configVals[f.key] ?? f.default ?? '')}
                  onChange={(e) => setConfigVals((prev) => ({ ...prev, [f.key]: e.target.value }))}
                />
                {f.help && <span className="text-[11px]" style={{ color: 'var(--text-dim)' }}>{f.help}</span>}
              </label>
            ))}
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setConfigTarget(null)} className="ul-btn">Cancel</button>
              <button type="submit" className="ul-btn ul-btn-primary">Save settings</button>
            </div>
          </form>
        </div>
      )}
    </div>
  )
}
