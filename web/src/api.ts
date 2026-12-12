export interface TokenUsage {
  uncached_input: number
  cache_read: number
  cache_write_5m: number
  cache_write_1h: number
  output: number
  reasoning_output: number
  cache_write: number
  input_total: number
  total: number
}

export interface CostBreakdown {
  uncached_input: number
  cache_read: number
  cache_write: number
  output: number
  no_cache_equivalent: number
  total: number
  cache_savings: number
  /** True when any priced event used a prefix-only (estimated) rate row. */
  estimated: boolean
  /** Read-only alias of `estimated`, kept by the API for older consumers. */
  inherited: boolean
}

export interface Bucket {
  key: string
  label: string
  tokens: TokenUsage
  cost: CostBreakdown
  events: number
  sessions: number
  /** Sum of the cost figures tools wrote themselves; null when none did. Not comparable to
   * `cost` when only some events carry one. */
  reported_cost: number | null
}

export interface Totals {
  tokens: TokenUsage
  cost: CostBreakdown
  reported_cost: number | null
  events: number
  priced_events: number
  sessions: number
  first_event: string | null
  last_event: string | null
}

export interface SeriesPoint {
  day: string
  client: string
  provider: string
  model: string
  source: string
  cost: number
  tokens: number
  events: number
}

export type CostState = 'priced' | 'free' | 'unpriced' | 'tier_unpriced' | 'unavailable'

export type Provenance = 'measured' | 'derived' | 'estimated' | 'inferred' | 'unavailable'

export type RawScalar = string | number | boolean | null

export type SpanKind =
  | 'turn'
  | 'user'
  | 'assistant'
  | 'reasoning'
  | 'model_call'
  | 'tool_call'
  | 'tool_result'
  | 'retrieval'
  | 'compaction'
  | 'error'
  | 'subagent'

export type SpanStatus = 'ok' | 'error' | 'interrupted' | 'aborted' | 'running' | 'unknown'

export type OutcomeLabel = 'successful' | 'partial' | 'failed' | 'abandoned' | 'unrated'

export interface Span {
  span_id: string
  parent_id: string | null
  record_parent: string | null
  source: string
  session_id: string
  turn_id: string | null
  agent_id: string | null
  is_sidechain: boolean
  seq: number
  kind: SpanKind
  name: string | null
  model: string | null
  status: SpanStatus
  started_at: string
  ended_at: string | null
  duration_ms: number | null
  duration_provenance: Provenance
  ttft_ms: number | null
  tokens: TokenUsage | null
  tokens_provenance: Provenance
  context_capacity: number | null
  capacity_provenance: Provenance
  retry_attempt: number | null
  error: string | null
  source_file: string
  record_offset: number
  record_length: number
  content_path: string | null
  detail: Record<string, RawScalar>
}

export interface Capabilities {
  trace: Provenance
  tokens: Provenance
  cost: Provenance
  context: Provenance
  latency: Provenance
}

export interface ContextSnapshot {
  span_id: string
  model: string | null
  started_at: string
  input_total: number | null
  tokens_provenance: Provenance
  capacity: number | null
  capacity_provenance: Provenance
  occupancy: number | null
  occupancy_provenance: Provenance
  delta_input: number | null
  added_span_ids: string[]
  compacted_before: boolean
}

export interface OutcomeSignals {
  aborted_turns: number
  interrupted_tools: number
  errors: number
  last_turn_status: SpanStatus
}

export interface OutcomeUpdate {
  outcome: OutcomeLabel
  notes: string
  tags: string[]
}

export interface Outcome extends OutcomeUpdate {
  source: string
  session_id: string
  updated_at: string | null
  signals: OutcomeSignals
}

export interface EconRow {
  key: string
  label: string | null
  ordinal: number | null
  started_at: string | null
  is_sidechain: boolean
  model_calls: number
  tool_calls: number
  tokens: TokenUsage | null
  tokens_provenance: Provenance
  cost: CostBreakdown | null
  cost_state: CostState
  duration_ms: number | null
  duration_provenance: Provenance
  errors: number
  retries: number | null
  amplification: number | null
  cache_hit_ratio: number | null
  tokens_per_second: number | null
}

export interface Economics {
  totals: EconRow
  by_turn: EconRow[]
  by_model: EconRow[]
  by_tool: EconRow[]
}

export interface Insight {
  kind: string
  severity: 'info' | 'warning' | 'critical'
  span_id: string
  message: string
  count: number
}

export interface Trace {
  source: string
  session_id: string
  capabilities: Capabilities
  spans: Span[]
  outcome: Outcome | null
  insights: Insight[]
}

export interface SpanContent {
  span_id: string
  content: string
  truncated: boolean
  redactions: number
}

export interface DeletedSession {
  deleted_spans: number
}

export interface SessionRow {
  session_id: string
  source: string
  client: string
  provider: string
  models: string[]
  start_time: string
  end_time: string
  request_count: number
  tokens: TokenUsage | null
  cost: CostBreakdown | null
  reported_cost: number | null
  cost_state: CostState
  cost_states: CostState[]
  is_sidechain: boolean
  currency: string
  project: string | null
  working_directory: string | null
  repository: string | null
  branch: string | null
  machine: string
  raw_source: string[]
  outcome: OutcomeLabel
  traced: boolean
  error_count: number
}

export interface UnknownModel {
  model: string
  tokens: number
  events: number
}

export interface Facets {
  states: Record<string, number>
  clients: Record<string, number>
  models: Record<string, number>
  projects: Record<string, number>
  outcomes: Record<string, number>
}

export type MatchKind = 'exact' | 'suffix' | 'estimated' | 'none'

export interface ModelMatch {
  /** The `match` key of the rate row this model priced against; null when unpriced. */
  match: string | null
  kind: MatchKind
}

export interface Report {
  generated_at: string
  rates_as_of: string
  /** Days since the oldest verified price; null when unknown. */
  rates_age_days: number | null
  /** Keyed by the raw model id of every `by_model` bucket. */
  model_matches: Record<string, ModelMatch>
  currency: string
  files_scanned: number
  files_in_slice: number
  totals: Totals
  by_client: Bucket[]
  by_provider: Bucket[]
  by_model: Bucket[]
  by_project: Bucket[]
  by_day: Bucket[]
  series: SeriesPoint[]
  sessions: SessionRow[]
  unknown_models: UnknownModel[]
  warnings: string[]
  scan_warnings: string[]
  warning_groups: WarningGroup[]
  facets: Facets
}

export type WarningSeverity = 'info' | 'caution' | 'critical'

export interface WarningInstance {
  kind: string
  message: string
  source: string
  file: string | null
  session_id: string | null
  severity: WarningSeverity
  delta_tokens: number | null
  delta_cost: number | null
  likely_cause: string | null
  auto_corrected: boolean
}

export interface WarningGroup {
  kind: string
  label: string
  count: number
  summary: string
  severity: WarningSeverity
  total_delta_tokens: number
  total_delta_cost: number
  worst_example: WarningInstance | null
  affected_sessions: number
  instances: WarningInstance[]
  /** @deprecated use `instances[].message` */
  warnings: string[]
}

export interface ClientInfo {
  id: string
  label: string
}

export type TokenDataKind = 'full' | 'session'

export interface SourceInfo {
  id: string
  label: string
  clients: string[]
  token_data: TokenDataKind
  path: string
  root_hint: string
  detected: boolean
  files: number
  capabilities: Capabilities
  /** Parser built from tool source and fixtures, not yet confirmed on a real session. */
  experimental: boolean
}

export interface Meta {
  clients: ClientInfo[]
  providers: string[]
  models: string[]
  projects: string[]
  first_day: string | null
  last_day: string | null
  rates_as_of: string
  rates_age_days: number | null
  currency: string
  files_scanned: number
  events: number
  warnings: string[]
  warning_summary: { critical: number; caution: number; info: number; total_delta_cost: number }
  session_warnings: Record<string, string[]>
  sources: SourceInfo[]
  client_last_seen: Record<string, string>
  model_last_seen: Record<string, string>
  project_last_seen: Record<string, string>
}

export type View = 'overview' | 'sessions' | 'sources' | 'pricing'

export type FacetGroup = 'states' | 'clients' | 'models' | 'projects'

export interface Query {
  since: string | null
  until: string | null
  search: string
  states: CostState[]
  clients: string[]
  models: string[]
  projects: string[]
  includeSidechains: boolean
  outcomes: OutcomeLabel[]
  traced: boolean | null
  hasErrors: boolean | null
}

/** One set of USD-per-million prices. Cache fields are absolute figures as published; null
 * means "not published", and the cost code derives it from the provider's ratio. */
export interface PriceSet {
  input: number
  output: number
  cache_read: number | null
  cache_write_5m: number | null
  cache_write_1h: number | null
}

export type RateVariant = PriceSet

export interface ProviderRules {
  cache_read: number
  cache_write_5m: number
  cache_write_1h: number
  batch: number
  free: boolean
}

/** A per-model override merged over the provider block; every field is optional. */
export interface PartialRules {
  cache_read: number | null
  cache_write_5m: number | null
  cache_write_1h: number | null
  batch: number | null
  free: boolean | null
}

/** Whole-request price once a request's total input reaches `min_input_tokens`. */
export interface RateBand extends PriceSet {
  min_input_tokens: number
  variants: Record<string, PriceSet> | null
}

/** A recurring UTC window (Monday = 0) with its own price. Hours are half-open [start, end). */
export interface RatePeak extends PriceSet {
  weekdays: number[]
  utc_hours: [number, number][]
}

/** A dated override of the row's price fields. A null field here may mean "omitted" (keeps the
 * row's value) or "derive"; the API does not distinguish them. */
export interface RatePeriod {
  from: string | null
  until: string | null
  input: number | null
  output: number | null
  cache_read: number | null
  cache_write_5m: number | null
  cache_write_1h: number | null
  variants: Record<string, PriceSet> | null
  bands: RateBand[] | null
  peak: RatePeak | null
}

export type RateStatus = 'ga' | 'preview' | 'retired'

export interface ModelRate extends PriceSet {
  match: string
  provider: string
  display: string
  variants: Record<string, PriceSet>
  bands: RateBand[]
  peak: RatePeak | null
  periods: RatePeriod[]
  cache_rules: PartialRules | null
  context_window: number | null
  /** Vendor page the figures were read from. */
  source: string | null
  /** Date a human read `source`; null = could not be verified. */
  verified: string | null
  status: RateStatus
  released: string | null
  retired: string | null
  note: string | null
  estimated: boolean
  inherited: boolean
  match_kind: MatchKind | null
}

export interface UnpricedModelEntry {
  match: string
  note: string
  status: 'watchlist' | 'no_list_price' | null
}

export interface RatePrefix {
  prefix: string
  provider: string | null
}

export interface RateTable {
  as_of: string
  currency: string
  units: string
  notes: string[]
  prefixes: RatePrefix[]
  providers: Record<string, ProviderRules>
  models: ModelRate[]
  unpriced_models: UnpricedModelEntry[]
}

export class ApiError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'ApiError'
  }
}

async function getJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, init)
  } catch {
    throw new ApiError('Could not reach the ai-usage-cost server. Is it still running?')
  }
  if (!response.ok) {
    throw new ApiError(`${path} responded ${response.status} ${response.statusText}`)
  }
  return (await response.json()) as T
}

export function fetchMeta(signal?: AbortSignal): Promise<Meta> {
  return getJson<Meta>('api/meta', { signal })
}

export function refresh(): Promise<Meta> {
  return getJson<Meta>('api/refresh', { method: 'POST' })
}

export function fetchRates(signal?: AbortSignal): Promise<RateTable> {
  return getJson<RateTable>('api/rates', { signal })
}

export function reportUrl(query: Query): string {
  const params = new URLSearchParams()
  if (query.since) params.set('since', query.since)
  if (query.until) params.set('until', query.until)
  const search = query.search.trim()
  if (search) params.set('search', search)
  const appendAll = (name: string, values: string[]) => {
    for (const value of values) params.append(name, value)
  }
  appendAll('states', query.states)
  appendAll('clients', query.clients)
  appendAll('models', query.models)
  appendAll('projects', query.projects)
  appendAll('outcomes', query.outcomes)
  if (!query.includeSidechains) params.set('include_sidechains', 'false')
  if (query.traced !== null) params.set('traced', String(query.traced))
  if (query.hasErrors !== null) params.set('has_errors', String(query.hasErrors))
  const queryString = params.toString()
  return queryString ? `api/report?${queryString}` : 'api/report'
}

export function fetchReport(query: Query, signal?: AbortSignal): Promise<Report> {
  return getJson<Report>(reportUrl(query), { signal })
}

function sessionPath(source: string, sessionId: string): string {
  return `api/sessions/${encodeURIComponent(source)}/${encodeURIComponent(sessionId)}`
}

export function fetchTrace(source: string, sessionId: string, signal?: AbortSignal): Promise<Trace> {
  return getJson<Trace>(`${sessionPath(source, sessionId)}/trace`, { signal })
}

export function fetchEconomics(
  source: string,
  sessionId: string,
  signal?: AbortSignal,
): Promise<Economics> {
  return getJson<Economics>(`${sessionPath(source, sessionId)}/economics`, { signal })
}

export function fetchContext(
  source: string,
  sessionId: string,
  signal?: AbortSignal,
): Promise<ContextSnapshot[]> {
  return getJson<ContextSnapshot[]>(`${sessionPath(source, sessionId)}/context`, { signal })
}

export function fetchOutcome(
  source: string,
  sessionId: string,
  signal?: AbortSignal,
): Promise<Outcome> {
  return getJson<Outcome>(`${sessionPath(source, sessionId)}/outcome`, { signal })
}

export function putOutcome(
  source: string,
  sessionId: string,
  update: OutcomeUpdate,
): Promise<Outcome> {
  return getJson<Outcome>(`${sessionPath(source, sessionId)}/outcome`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(update),
  })
}

export function fetchSpanContent(
  source: string,
  sessionId: string,
  spanId: string,
  signal?: AbortSignal,
): Promise<SpanContent> {
  const path = `${sessionPath(source, sessionId)}/spans/${encodeURIComponent(spanId)}/content`
  return getJson<SpanContent>(path, { signal })
}

export function deleteSession(source: string, sessionId: string): Promise<DeletedSession> {
  return getJson<DeletedSession>(sessionPath(source, sessionId), { method: 'DELETE' })
}
