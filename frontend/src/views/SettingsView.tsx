import { useEffect, useState } from 'react'
import { Eye, EyeOff, Palette, QrCode, Save } from 'lucide-react'
import { api } from '../api'
import type { UiPrefs } from '../types'

interface Props {
  uiPrefs: UiPrefs
  onUpdatePrefs: (patch: Partial<UiPrefs>) => Promise<void>
  onOpenQr: () => void
}

const ACCENTS = ['#00d4ff', '#00ff88', '#ff6b00', '#3b82f6', '#f43f5e', '#eab308']
const PANEL_LABELS: Record<string, string> = {
  avatar: 'Holographic 3D Avatar',
  telemetry: 'Hardware & Hybrid Rust Telemetry',
  dispatch: 'Command & Swarm Dispatch',
  feed: 'Live Activity Log',
  agents: 'Active Agent Roster Strip',
}

export function SettingsView({ uiPrefs, onUpdatePrefs, onOpenQr }: Props) {
  const [assistant, setAssistant] = useState({
    assistant_name: 'ULTRON',
    user_name: '',
    voice_name: 'Charon',
    available_voices: ['Charon', 'Puck', 'Kore', 'Fenrir', 'Aoede'],
    response_language: 'Bengali',
    wake_word_enabled: false,
    push_to_talk_enabled: false,
    media_resolution: 'medium',
    android_device_ip: '',
  })
  const [savedMsg, setSavedMsg] = useState('')

  useEffect(() => {
    api.get<typeof assistant>('/api/settings/assistant').then(setAssistant).catch(() => {})
  }, [])

  const saveAssistant = async () => {
    await api.put('/api/settings/assistant', assistant)
    setSavedMsg('Assistant preferences saved.')
    setTimeout(() => setSavedMsg(''), 2500)
  }

  const togglePanel = (id: string) => {
    const next = uiPrefs.panels.map((p) => p.id === id ? { ...p, visible: !p.visible } : p)
    onUpdatePrefs({ panels: next })
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold">Workspace Customization & Settings</h1>
          <p className="text-xs" style={{ color: 'var(--text-muted)' }}>
            Personalize theme, density, holographic avatar rendering, visible panels, voice, and language.
          </p>
        </div>
        <button onClick={onOpenQr} className="ul-btn text-xs"><QrCode size={14} /> Pair phone QR</button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <section className="ul-card flex flex-col gap-4">
          <h2 className="text-sm font-semibold flex items-center gap-2"><Palette size={15} style={{ color: 'var(--primary)' }} /> Appearance & Layout</h2>
          <div className="flex flex-col gap-1.5 text-xs">
            <span>Theme</span>
            <div className="grid grid-cols-4 gap-2">
              {(['obsidian', 'midnight', 'slate', 'light'] as const).map((t) => (
                <button
                  key={t}
                  onClick={() => onUpdatePrefs({ theme: t })}
                  className="ul-btn capitalize text-xs"
                  style={uiPrefs.theme === t ? { borderColor: 'var(--primary)', background: 'rgba(0,212,255,0.14)' } : undefined}
                >
                  {t}
                </button>
              ))}
            </div>
          </div>

          <div className="flex flex-col gap-1.5 text-xs">
            <span>Accent Color</span>
            <div className="flex items-center gap-2 flex-wrap">
              {ACCENTS.map((c) => (
                <button
                  key={c}
                  onClick={() => onUpdatePrefs({ accent: c })}
                  className="w-7 h-7 rounded-full cursor-pointer"
                  style={{ background: c, outline: uiPrefs.accent === c ? '2px solid var(--text)' : 'none', outlineOffset: 2 }}
                  aria-label={`Accent ${c}`}
                />
              ))}
              <input
                type="color"
                value={uiPrefs.accent}
                onChange={(e) => onUpdatePrefs({ accent: e.target.value })}
                className="w-9 h-7 rounded cursor-pointer border-0 bg-transparent"
                aria-label="Custom accent color"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 text-xs">
            <label className="flex flex-col gap-1">
              <span>Density</span>
              <select className="ul-input" value={uiPrefs.density} onChange={(e) => onUpdatePrefs({ density: e.target.value as UiPrefs['density'] })}>
                <option value="comfortable">Comfortable</option>
                <option value="compact">Compact</option>
              </select>
            </label>
            <label className="flex flex-col gap-1">
              <span>Font Scale</span>
              <select className="ul-input" value={uiPrefs.fontScale} onChange={(e) => onUpdatePrefs({ fontScale: e.target.value as UiPrefs['fontScale'] })}>
                <option value="small">Small</option>
                <option value="normal">Normal</option>
                <option value="large">Large</option>
              </select>
            </label>
          </div>

          <div className="flex flex-wrap gap-4 text-xs">
            <label className="flex items-center gap-2 cursor-pointer">
              <input type="checkbox" checked={uiPrefs.showFaceSurface} onChange={(e) => onUpdatePrefs({ showFaceSurface: e.target.checked })} />
              Solid shaded face facets
            </label>
            <label className="flex items-center gap-2 cursor-pointer">
              <input type="checkbox" checked={uiPrefs.showFaceWireframe} onChange={(e) => onUpdatePrefs({ showFaceWireframe: e.target.checked })} />
              Holographic wireframe mesh
            </label>
          </div>

          <div className="flex flex-col gap-1.5 text-xs pt-2" style={{ borderTop: '1px solid var(--border)' }}>
            <span>Command Center Panels</span>
            {uiPrefs.panels.map((p) => (
              <button
                key={p.id}
                onClick={() => togglePanel(p.id)}
                className="ul-surface-2 rounded-lg px-3 py-2 flex items-center justify-between cursor-pointer text-xs"
              >
                <span>{PANEL_LABELS[p.id] || p.id}</span>
                {p.visible ? <Eye size={14} style={{ color: 'var(--primary)' }} /> : <EyeOff size={14} style={{ color: 'var(--text-dim)' }} />}
              </button>
            ))}
          </div>
        </section>

        <section className="ul-card flex flex-col gap-3">
          <h2 className="text-sm font-semibold">Assistant & Voice</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            <label className="flex flex-col gap-1">
              <span>Assistant Name</span>
              <input className="ul-input" value={assistant.assistant_name} onChange={(e) => setAssistant({ ...assistant, assistant_name: e.target.value })} />
            </label>
            <label className="flex flex-col gap-1">
              <span>Your Name</span>
              <input className="ul-input" value={assistant.user_name} onChange={(e) => setAssistant({ ...assistant, user_name: e.target.value })} />
            </label>
            <label className="flex flex-col gap-1">
              <span>Live Voice</span>
              <select className="ul-input" value={assistant.voice_name} onChange={(e) => setAssistant({ ...assistant, voice_name: e.target.value })}>
                {assistant.available_voices.map((v) => <option key={v} value={v}>{v}</option>)}
              </select>
            </label>
            <label className="flex flex-col gap-1">
              <span>Response Language</span>
              <input className="ul-input" value={assistant.response_language} onChange={(e) => setAssistant({ ...assistant, response_language: e.target.value })} />
            </label>
            <label className="flex flex-col gap-1">
              <span>Vision Media Resolution</span>
              <select className="ul-input" value={assistant.media_resolution} onChange={(e) => setAssistant({ ...assistant, media_resolution: e.target.value })}>
                <option value="low">Low (fastest)</option>
                <option value="medium">Medium (balanced)</option>
                <option value="high">High (sharpest text)</option>
              </select>
            </label>
            <label className="flex flex-col gap-1">
              <span>Android Wireless ADB IP</span>
              <input className="ul-input font-mono-tech" placeholder="192.168.1.42" value={assistant.android_device_ip} onChange={(e) => setAssistant({ ...assistant, android_device_ip: e.target.value })} />
            </label>
          </div>
          <label className="flex items-center gap-2 text-xs cursor-pointer mt-1">
            <input type="checkbox" checked={assistant.wake_word_enabled} onChange={(e) => setAssistant({ ...assistant, wake_word_enabled: e.target.checked })} />
            Enable offline wake word ("Hey Ultron")
          </label>
          <label className="flex items-center gap-2 text-xs cursor-pointer">
            <input type="checkbox" checked={assistant.push_to_talk_enabled} onChange={(e) => setAssistant({ ...assistant, push_to_talk_enabled: e.target.checked })} />
            Enable push-to-talk (Ctrl+Space)
          </label>
          {savedMsg && <p className="text-xs" style={{ color: 'var(--success)' }}>{savedMsg}</p>}
          <button onClick={saveAssistant} className="ul-btn ul-btn-primary self-start mt-2">
            <Save size={14} /> Save assistant settings
          </button>
        </section>
      </div>
    </div>
  )
}
