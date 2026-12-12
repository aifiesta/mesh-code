// Mirror of engine/meshharness/protocol.py. Keep the two in step — the
// string literals are the wire contract, not decoration.

export const Ev = {
  SETTINGS: 'settings',
  FX: 'fx',
  CATALOG: 'catalog',
  ROUTE_EXPLAIN: 'route.explain',
  DIR_LISTING: 'dir.listing',
  FILE_PREVIEW: 'file.preview',
  FILE_INDEX: 'file.index',
  FILE_OP: 'file.op',
  TERM_OUTPUT: 'term.output',
  TERM_READY: 'term.ready',
  FOLDERS: 'folders',
  CONFIG_ERROR: 'config.error',
  SESSION_STARTED: 'session.started',
  SESSION_CLOSED: 'session.closed',
  TURN_STARTED: 'turn.started',
  TURN_FINISHED: 'turn.finished',
  TURN_ABORTED: 'turn.aborted',
  HOP_STARTED: 'hop.started',
  ASSISTANT_DELTA: 'assistant.delta',
  ASSISTANT_MESSAGE: 'assistant.message',
  ASSISTANT_PROGRESS: 'assistant.progress',
  TOOL_PROPOSED: 'tool.proposed',
  TOOL_DECIDED: 'tool.decided',
  TOOL_STARTED: 'tool.started',
  TOOL_RESULT: 'tool.result',
  TOOL_SKIPPED: 'tool.skipped',
  TOOL_REPAIRED: 'tool.repaired',
  PLAN_UPDATED: 'plan.updated',
  SERVER_STARTED: 'server.started',
  SERVER_STOPPED: 'server.stopped',
  FILE_CHANGED: 'file.changed',
  MEMORY_NOTE: 'memory.note',
  ASK_USER: 'ask.user',
  STATUS: 'status',
  NOTICE: 'notice',
  ERROR: 'error',
  COMPACTED: 'compacted',
  ROUTED: 'routed',
  HELPERS: 'helpers',
  ENGINE_READY: 'engine.ready',
  HISTORY: 'history',
  CHAT_CLEARED: 'chat.cleared',
  JOURNAL: 'journal',
  KEY_RESULT: 'key.result',
  MILO_LINK: 'milo.link',
  PROFILE: 'profile',
  LOCAL_STATUS: 'local.status',
  LOCAL_PROGRESS: 'local.progress',
  LOCAL_READY: 'local.ready',
} as const

export const Req = {
  PROMPT: 'prompt',
  INTERRUPT: 'interrupt',
  APPROVAL_RESPONSE: 'approval.response',
  ASK_RESPONSE: 'ask.response',
  SET_MODE: 'set.mode',
  SET_MODEL: 'set.model',
  SET_ROUTE: 'set.route',
  ESCALATE: 'escalate',
  DEESCALATE: 'deescalate',
  LOCAL_STATUS: 'local.status',
  LOCAL_INSTALL: 'local.install',
  LOCAL_CANCEL: 'local.cancel',
  LOCAL_DELETE: 'local.delete',
  LOCAL_SERVER: 'local.server',
  LOCAL_REFRESH: 'local.refresh',
  LOCAL_DECLINE: 'local.decline',
  SET_STYLE: 'set.style',
  OPEN_WORKSPACE: 'open.workspace',
  ADD_FOLDER: 'add.folder',
  REMOVE_FOLDER: 'remove.folder',
  NEW_SESSION: 'new.session',
  NEW_CHAT: 'new.chat',
  GET_HISTORY: 'get.history',
  GET_JOURNAL: 'get.journal',
  CLOSE_SESSION: 'close.session',
  STOP_SERVER: 'stop.server',
  COMPACT: 'compact',
  SAVE_KEY: 'save.key',
  CLEAR_KEY: 'clear.key',
  MILO_SIGN_IN: 'milo.sign_in',
  MILO_CANCEL: 'milo.cancel',
  SET_CONFIG: 'set.config',
  LIST_DIR: 'list.dir',
  READ_FILE: 'read.file',
  FIND_FILES: 'find.files',
  CREATE_ENTRY: 'create.entry',
  RENAME_ENTRY: 'rename.entry',
  DELETE_ENTRY: 'delete.entry',
  TERM_RUN: 'term.run',
  TERM_INTERRUPT: 'term.interrupt',
  TERM_CLOSE: 'term.close',
  ROUTE_PREVIEW: 'route.preview',
  LIST_MODELS: 'list.models',
} as const

export type WireEvent = {
  v: number
  seq: number
  type: string
  session: string | null
  ts: number
  data: any
}

export type Mode = 'default' | 'accept-edits' | 'auto' | 'bypass'

export const MODES: { id: Mode; label: string; blurb: string }[] = [
  { id: 'default', label: 'Ask every time', blurb: 'Confirm every file write and command' },
  { id: 'accept-edits', label: 'Accept edits', blurb: 'Auto-approve writes inside this project' },
  { id: 'auto', label: 'Auto', blurb: 'Also auto-approve shell commands — anything writing outside this project still asks' },
  { id: 'bypass', label: 'Bypass', blurb: 'Approve everything — dangerous shapes still ask' },
]

export type PlanStep = { index: number; title: string; status: string }
export type Plan = {
  steps: PlanStep[]; summary: string; done: number; total: number; complete: boolean
}

export type ToolCard = {
  callId: string
  name: string
  summary: string
  args: any
  status: 'proposed' | 'running' | 'ok' | 'error' | 'denied' | 'skipped'
  result?: string
  preview?: any
  deduped?: boolean
  reason?: string
}

export type Msg =
  | { kind: 'user'; id: string; text: string; attachments?: string[]; refs?: string[] }
  | { kind: 'assistant'; id: string; text: string; streaming?: boolean; model?: string }
  | { kind: 'tool'; id: string; card: ToolCard }
  | { kind: 'notice'; id: string; level: string; text: string; detail?: any }
  | { kind: 'turn'; id: string; cost: number; tokens: number; elapsed: number; model: string; hops: number; estimated?: boolean; bill?: Bill | null
      /** Steps that ran on the local model, and whether the turn stepped up from it. */
      localSteps?: number; steppedUp?: boolean
      /** Deep work helpers that wrote pieces of this task (their cost is in `cost`). */
      helpers?: { n: number; title: string; status: string; cost: number; steps: number }[] | null }
  | { kind: 'server'; id: string; url: string; pid: number; port: number; cmd: string; stopped?: boolean }
  | { kind: 'plan'; id: string; plan: Plan }
  | { kind: 'helpers'; id: string; callId: string; run: HelperRun }
  | { kind: 'ask'; id: string; ask: Ask; answered?: string[] }

/** Deep work helpers (engine helpers.py): cheap models writing pieces of
 *  one task at the same time, for Opus to review and join. */
export type HelperRow = {
  n: number; title: string; files: string[]; status: string
  cost: number; steps: number; secs: number; estimated?: boolean
}
export type HelperRun = { model: string; helpers: HelperRow[]; working: number; cost: number }

export type Approval = {
  token: string; callId: string; name: string; summary: string
  preview: any; blockedReason?: string; mode: string
}

export type AskQuestion = {
  question: string; header?: string
  options?: { label: string; description?: string }[]
  multiSelect?: boolean
}
// fromApp: asked by the app itself (not the model), so there is no model to
// leave the choice to and no free-text answer.
export type Ask = { token: string; questions: AskQuestion[]; fromApp?: boolean }

export type Status = {
  model: string; mode: Mode; route_mode: string; session_cost: number
  session_tokens: number; workspace: string; busy: boolean
  /** The turn IN FLIGHT: the model a hop actually ran on (the router may
   *  have picked it, so it is not necessarily `model`), and the spend so
   *  far. Session totals only move when a turn ends. */
  turn_model?: string | null
  turn_cost?: number
  turn_tokens?: number
  turn_estimated?: boolean
  /** The last hop of the turn in flight ran on the local model. */
  turn_local?: boolean
  /** Where the turn in flight, and the session so far, spent tokens and money. */
  turn_bill?: Bill | null
  session_bill?: Bill | null
  servers: { pid: number; port: number; url: string; cmd: string }[]
  /** Today's share of a monthly plan (engine core/dailycap). Shares only,
   *  never money. Off unless a monthly plan is set. */
  daily_cap?: DailyCap
}

export type DailyCap =
  | { enabled: false }
  | { enabled: true; used_pct: number; left_pct: number; capped: boolean
      /** ISO dates (the computer's own day). */
      next_share_on: string; month_resets_on: string | null }

/** Where a bill went. Cached and cache-written input are billed apart from
 *  fresh input; thinking is a share of output, never added on top of it.
 *  `estimated` means the split was worked out from catalog prices because
 *  the gateway sent no breakdown. */
export type Bill = {
  fresh_tokens: number; cached_tokens: number; cache_write_tokens: number
  output_tokens: number; thinking_tokens: number
  fresh_usd: number; cached_usd: number; cache_write_usd: number
  output_usd: number; thinking_usd: number; other_usd: number
  estimated: boolean
}

const BILL_NUMBERS = ['fresh_tokens', 'cached_tokens', 'cache_write_tokens', 'output_tokens',
  'thinking_tokens', 'fresh_usd', 'cached_usd', 'cache_write_usd', 'output_usd',
  'thinking_usd', 'other_usd'] as const

export function addBills(a?: Bill | null, b?: Bill | null): Bill | null {
  if (!a) return b ?? null
  if (!b) return a
  const out = { ...a, estimated: a.estimated || b.estimated }
  for (const k of BILL_NUMBERS) out[k] = (a[k] ?? 0) + (b[k] ?? 0)
  return out
}

/** Dollars in a bill. Thinking is inside output, so it is not added. */
export const billTotal = (b: Bill) =>
  (b.fresh_usd ?? 0) + (b.cached_usd ?? 0) + (b.cache_write_usd ?? 0) + (b.output_usd ?? 0) + (b.other_usd ?? 0)

/** Parts of a bill are often fractions of a cent: keep enough digits to see them. */
export const fmtSmallUsd = (n: number) =>
  !n ? '$0' : n >= 1 ? '$' + n.toFixed(2) : n >= 0.01 ? '$' + n.toFixed(3)
    : n >= 0.0001 ? '$' + n.toFixed(4) : '$' + n.toFixed(6)

/** "75,512 tok" is wider than the pill; "75.5k" is not. */
export function fmtTokens(n: number): string {
  if (!n) return '0'
  if (n < 1000) return String(n)
  if (n < 1_000_000) return `${(n / 1000).toFixed(n < 10_000 ? 1 : 0)}k`
  return `${(n / 1_000_000).toFixed(2)}M`
}

// ---- settings surface, rendered from the engine's own schema -------------

export type SettingOption = { value: any; label: string; blurb?: string }

export type SettingSpec = {
  key: string
  category: string
  /** enum | bool | int | weights | text | model | model_list */
  type: string
  label: string
  help?: string
  why?: string
  options?: SettingOption[]
  default?: any
  value?: any
  min?: number
  max?: number
  multiline?: boolean
  zero_label?: string
  depends_on?: Record<string, any>
}

export type SettingsDoc = {
  categories: { id: string; label: string; blurb: string }[]
  settings: SettingSpec[]
}

export type CatalogModel = {
  id: string
  context_length?: number
  model_type?: string
  supports_thinking?: boolean
  input_modalities?: string[]
  output_modalities?: string[]
  is_free?: boolean
  pricing?: Record<string, number | string>
  /** A model that runs on this machine (the engine's local layer). */
  local?: boolean
  name?: string
  installed?: boolean
  size_bytes?: number
  /** On the `local/auto` row: the concrete model it resolves to. */
  resolves_to?: string
}

export type DirEntry = {
  name: string; dir: boolean; size: number
  noisy: boolean; hidden: boolean; path: string
}

export type FilePreview = {
  path: string; content: string; size?: number; lines?: number
  binary?: boolean; too_large?: boolean; error?: string
  /** Absolute root the path is relative to (set by the engine). */
  root?: string
}

export type Root = {
  path: string; name: string
  /** Set when this root IS an open session's workspace — the node doubles
   *  as the session: clicking it switches to that chat. */
  sessionId?: string
  busy?: boolean
}

export type SessionSummary = {
  id: string
  title: string
  workspace: string
  busy: boolean
  /** Unix seconds, from the engine. Used to group the list by day. */
  createdAt?: number
}

export type Profile = {
  signed_in: boolean
  key_hint: string
  key_source: string
  gateway: string
  version: string
  config_dir: string
  models: number
  /** What THIS APP has spent. Not an account balance — the gateway exposes
   *  none to a data-plane key, so this is a local tally, labelled as one. */
  lifetime?: { cost: number; tokens: number; turns: number; since: number | null }
  account_url?: string
  /** Set when the key came from Sign in with Milo: the company's budget for this person. */
  milo?: MiloAccount | null
}

export type MiloAccount = {
  company: string
  department: string | null
  leftUsd: number
  totalUsd: number
  providers: string[]
  defaultModel: string | null
  canRequest: boolean
}

export type RouteExplain = {
  available: boolean
  mode: string
  cohort: string | null
  difficulty?: string
  /** Task level by name, and the rule that set it — picks from the per-level scores only. */
  task?: string | null
  why?: string | null
  thinking?: string | null
  weights?: Record<string, number>
  pick?: string
  ranked: any[]
  reason?: string
}

/** $/1M tokens for a catalog row, preferring discounted then per-1M then per-1k. */
export function pricePerM(m: CatalogModel, kind: 'prompt' | 'completion'): number | null {
  if (m.is_free) return 0
  const p = m.pricing ?? {}
  for (const [key, mult] of [
    [`${kind}_usd_per_1m_discounted`, 1],
    [`${kind}_usd_per_1m`, 1],
    [`${kind}_usd_per_1k`, 1000],
  ] as [string, number][]) {
    const v = p[key]
    if (v !== undefined && v !== null) {
      const n = Number(v)
      if (Number.isFinite(n)) return n * mult
    }
  }
  return null
}

export const fmtUsd = (n: number | null) =>
  n === null ? '—' : n === 0 ? 'free'
    : n < 1 ? `$${n.toFixed(3)}` : `$${n.toFixed(2)}`

export type LocalJob = {
  id: string; kind: 'model' | 'runtime'; target: string
  phase: 'queued' | 'downloading' | 'verifying' | 'done' | 'error' | 'cancelled'
  bytes: number; total: number; rate_bps: number; eta_s: number | null; error: string | null
}

export type LocalModelRow = {
  id: string; label: string; bytes: number; ctx_max: number; ctx: number | null
  installed: boolean; fits: boolean; slow: boolean; tight?: boolean; recommended: boolean
  family?: string; license?: string; job: LocalJob | null
}

/** The engine's local model layer (local/manager.py status()). */
export type LocalStatus = {
  enabled: boolean
  booted: boolean
  hardware: {
    os: string; arch: string; ram_gb: number; avail_gb: number; cores: number
    gpu: { kind: string; name: string; vram_gb: number; driver: string }
    disk_free_gb: number; probe_failed: boolean
  } | null
  probe_failed: boolean
  recommended: { model: string; ctx: number; reason: string; slow: boolean } | null
  /** The setup card's question: a model that fits, not yet downloaded or declined. */
  offer: { model: string; bytes: number; label: string; ctx: number } | null
  runtime: { tag: string | null; variant: string | null; source: string; path?: string | null; error?: string | null }
  models: LocalModelRow[]
  default_model: string | null
  server: { state: string; model: string | null; port: number | null; ctx: number | null
            pid: number | null; held: boolean; error: string | null; started_at: number | null }
  jobs: LocalJob[]
  needs_confirm: { model: string; bytes: number; reason: 'size' | 'slow' } | null
  declined: boolean
  restart_needed: boolean
  boot_error: string | null
}

export const fmtBytes = (n: number) =>
  n >= 1e9 ? `${(n / 1e9).toFixed(n >= 1e10 ? 0 : 1)} GB`
    : n >= 1e6 ? `${Math.round(n / 1e6)} MB`
      : n >= 1e3 ? `${Math.round(n / 1e3)} KB` : `${n} B`

export const fmtCtx = (n?: number) =>
  !n ? '—' : n >= 1000 ? `${Math.round(n / 1000)}k` : String(n)

/** Left-truncate a path so the filename always survives. Replaces a CSS
 *  `direction: rtl` trick that moved the leading "/" to the end. */
export function shortPath(p: string, keep = 3): string {
  if (!p) return ''
  const parts = p.split('/').filter(Boolean)
  if (parts.length <= keep) return p.startsWith('/') ? '/' + parts.join('/') : parts.join('/')
  return '…/' + parts.slice(-keep).join('/')
}
