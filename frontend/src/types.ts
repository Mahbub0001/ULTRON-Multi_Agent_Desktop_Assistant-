export type NavView =
  | 'command'
  | 'agents'
  | 'workflows'
  | 'providers'
  | 'approvals'
  | 'audit'
  | 'plugins'
  | 'security'
  | 'settings'

export interface Telemetry {
  cpu_percent: number
  ram_percent: number
  ram_used_gb: number
  ram_total_gb: number
  disk_percent: number
  disk_free_gb: number
  battery: { percent: number; plugged: boolean } | null
  platform: string
  python: string
  rust_native: boolean
  rust_version: string
  timestamp: number
}

export interface AgentHistoryItem {
  task: string
  result: string
  status: string
  timestamp: number
  steps?: Array<{
    step: number
    thought: string
    tool: string
    args: Record<string, unknown>
    observation: string
  }>
}

export interface AgentRecord {
  id: string
  name: string
  role: string
  specialty: string
  color: string
  avatar_symbol: string
  avatar_icon: string
  system_instruction: string
  provider_id: string
  model: string
  allowed_tools: string[]
  allowed_paths: string[]
  blocked_commands: string[]
  memory_scope: 'private' | 'shared'
  max_iterations: number
  enabled: boolean
  state: 'IDLE' | 'QUEUED' | 'WORKING' | 'PAUSED' | 'WAITING_APPROVAL' | 'COMPLETED' | 'ERROR' | 'CANCELLED'
  current_task: string
  status_message: string
  latest_result: string
  last_active: number
  queued_count: number
  queued_tasks: string[]
  history: AgentHistoryItem[]
  ambient_thought: string
}

export interface ProviderRecord {
  id: string
  name: string
  kind: 'gemini' | 'openai' | 'anthropic' | 'ollama'
  base_url: string
  default_model: string
  models: string[]
  requires_key: boolean
  enabled: boolean
  description: string
  has_key: boolean
  masked_key: string
  cooling_down: boolean
}

export interface ProvidersState {
  active_provider: string
  fallback_chain: string[]
  vault_encrypted: boolean
  providers: ProviderRecord[]
}

export interface WorkflowStep {
  id: string
  name: string
  agent_id: string
  prompt_template: string
  depends_on: string[]
}

export interface WorkflowTemplate {
  id: string
  name: string
  description: string
  category: string
  steps: WorkflowStep[]
}

export interface WorkflowRunStep {
  id: string
  name: string
  agent_id: string
  depends_on: string[]
  status: 'pending' | 'running' | 'completed' | 'error'
  output: string
  error: string
}

export interface WorkflowRun {
  id: string
  workflow_id: string
  workflow_name: string
  input: string
  status: 'running' | 'completed' | 'error' | 'cancelled'
  started_at: number
  finished_at: number | null
  steps: Record<string, WorkflowRunStep>
}

export interface AuditEvent {
  id: string
  timestamp: number
  category: string
  actor: string
  action: string
  status: string
  detail: string
  provider: string
  model: string
  tokens_in: number
  tokens_out: number
  latency_ms: number
  cost_usd: number
}

export interface AuditStats {
  total_events: number
  error_count: number
  blocked_count: number
  error_rate: number
  tokens_in: number
  tokens_out: number
  total_tokens: number
  cost_usd: number
  avg_latency_ms: number
  by_category: Record<string, number>
  by_provider: Record<string, number>
}

export interface ApprovalItem {
  id: string
  key: string
  title: string
  detail: string
  agent_name: string
  risk_level: string
  created_at: number
  expires_at: number
}

export interface PluginRecord {
  name: string
  description: string
  file: string
  valid: boolean
  error: string
  enabled: boolean
  settings_schema?: {
    plugin: string
    namespace: string
    title: string
    fields: Array<{ key: string; label?: string; type?: string; secret?: boolean; default?: unknown; help?: string }>
    values: Record<string, unknown>
  } | null
}

export interface SecurityPolicy {
  enforce_sandbox: boolean
  require_approval_for_risky: boolean
  risky_tools: string[]
  allowed_paths: string[]
  blocked_command_patterns: string[]
  max_concurrent_agents: number
}

export interface PanelConfig {
  id: 'avatar' | 'dispatch' | 'agents' | 'telemetry' | 'feed'
  visible: boolean
}

export interface UiPrefs {
  theme: 'obsidian' | 'midnight' | 'slate' | 'light'
  accent: string
  density: 'compact' | 'comfortable'
  fontScale: 'small' | 'normal' | 'large'
  showFaceWireframe: boolean
  showFaceSurface: boolean
  panels: PanelConfig[]
}

export interface AvatarMeshData {
  verts: number[][]
  normals: number[][]
  faces: number[][]
  edges: number[][]
  jaw: number[]
  brow: number[]
  lips: number[]
  lip_centre: number[]
  fade: number[]
  face_group: number[]
  landmarks: Record<string, number[]>
  span: number[]
  jaw_pivot: number[]
  jaw_max: number
}
