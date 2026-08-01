import axios from 'axios'

const api = axios.create({ baseURL: '/api/v1' })

// ─── Types mirroring backend schemas ─────────────────────────────────────────

export interface FeatureSpec {
  title: string
  description: string
  raw_event_samples?: Record<string, unknown>[]
}

export interface InstrumentationResult {
  run_id: string
  feature_title: string
  status: 'pending' | 'running' | 'success' | 'failed'
  schema?: {
    table_name: string
    ddl: string
    ordering_key: string[]
    partition_by?: string
    ttl_expression?: string
    materialized_views: string[]
    rationale: string
  }
  executed_at?: string
  trace_url?: string
  error?: string
}

export interface AnalyticsQuery {
  question: string
  tables?: string[]
  time_range_days?: number
}

export interface Insight {
  title: string
  summary: string
  sql_used?: string
  confidence: 'high' | 'medium' | 'low'
  supporting_data?: Record<string, unknown>
  context_refs: string[]
}

export interface AnalyticsResult {
  run_id: string
  question: string
  status: 'pending' | 'running' | 'success' | 'failed'
  insights: Insight[]
  trace_url?: string
  error?: string
}

export interface ContextEntry {
  key: string
  value: string
  category: string
  source: string
  version: number
  updated_at: string
}

export interface TraceListItem {
  id: string
  name: string
  timestamp: string
  input?: Record<string, unknown>
}

// ─── API calls ────────────────────────────────────────────────────────────────

export const runInstrumentation = (spec: FeatureSpec) =>
  api.post<InstrumentationResult>('/instrumentation/run', spec).then(r => r.data)

export const askAnalytics = (query: AnalyticsQuery) =>
  api.post<AnalyticsResult>('/analytics/ask', query).then(r => r.data)

export const getContext = () =>
  api.get<ContextEntry[]>('/context/').then(r => r.data)

export const upsertContext = (entries: ContextEntry[]) =>
  api.post('/context/upsert', entries).then(r => r.data)

export const listTraces = (limit = 20) =>
  api.get('/traces/', { params: { limit } }).then(r => r.data)

export const getTrace = (id: string) =>
  api.get(`/traces/${id}`).then(r => r.data)
